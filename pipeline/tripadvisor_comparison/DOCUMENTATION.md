# Clip-to-Trip × Google Maps Places — Comparison Study

## Purpose

The thesis positions Clip-to-Trip as *augmenting* established travel platforms rather than replicating them. This comparison turns that claim into a quantitative finding by asking: **how many of the places surfaced by Clip-to-Trip are also considered prominent by Google Maps?**

---

## Why Google Maps, not TripAdvisor (scraping attempt)

The original plan used TripAdvisor scraping as the reference platform. During implementation, TripAdvisor's Cloudflare bot-protection fully blocked headless browsers — even with stealth plugins and proper TLS fingerprinting, every request returned a 403 with an empty page. Google Maps Places API was chosen as the replacement for the following reasons:

- **Official API** — reproducible, citable, no scraping or ToS concerns
- **Exact matching** — Clip-to-Trip already stores a `google_place_id` for every geocoded place, so matching requires no fuzzy logic or coordinate proximity estimation
- **Better baseline** — Google Maps is the world's most widely used travel discovery tool; it is arguably a stronger "establishment" baseline than TripAdvisor

**TripAdvisor Content API (official) is now also available** — see `ta_scraper.py` below. The official API provides actual TripAdvisor rankings (`ranking_data.ranking`), which is the primary advantage over the Google Maps prominence-score proxy.

---

## TripAdvisor Content API (`ta_scraper.py`)

Uses the **TripAdvisor Content API** — the official partner API at `https://api.content.tripadvisor.com/api/v1/`.

### Two-phase collection

**Phase 1 — Search:** `GET /location/search` with `searchQuery` + `category` (attractions or restaurants) collects up to 10 `location_id`s per query. 15 queries per city → ~120–150 unique IDs (deduplicated).

**Phase 2 — Details:** `GET /location/{locationId}/details` fetches full details per ID including the official TripAdvisor city ranking, rating, review count, coordinates, price level, and categories.

### API budget

| Operation | Calls per city | Both cities |
|-----------|----------------|-------------|
| Search (15 queries × 1) | 15 | 30 |
| Details (~130 unique IDs) | ~130 | ~260 |
| **Total** | **~145** | **~290** |

Monthly quota: 5,000 calls. A full two-city run costs ~290 calls (~6% of monthly budget).

### Key advantage: official TripAdvisor ranking

The details response includes `ranking_data`:
```json
{
  "ranking_data": {
    "ranking": "3",
    "ranking_out_of": "1247",
    "ranking_string": "#3 of 1,247 things to do in Seoul"
  }
}
```

This gives the *actual* TripAdvisor rank within the city — no need for the prominence-score proxy used for Google Maps. Places are sorted by `ta_rank` (ascending) in the output; places without ranking data fall back to prominence-score ordering.

### Authentication

Add key to `.env`:
```
TRIPADVISOR_API_KEY=your_key_here
```

### Output fields per place

| Field | Description |
|-------|-------------|
| `ta_location_id` | TripAdvisor location ID |
| `name` | Place name |
| `address` | Formatted address |
| `latitude` / `longitude` | Coordinates from the API |
| `rating` | 1–5 star rating |
| `review_count` | Total number of user ratings |
| `price_tier` | `$` / `$$` / `$$$` / `$$$$` (from `price_level`) |
| `ta_rank` | Official TripAdvisor city ranking (null if not available) |
| `ta_rank_out_of` | Total ranked places in city |
| `ctc_category` | Mapped to Clip-to-Trip category |
| `description` | Editorial description |
| `web_url` | TripAdvisor listing URL |
| `prominence_score` | Fallback: `rating × log10(review_count + 1)` |
| `ranking` | Unified rank field (TA rank first, prominence-based fallback) |

### Matching with Clip-to-Trip

TripAdvisor data does **not** carry a `google_place_id`, so `compare.py`'s exact place_id matching does not apply. Matching requires:

1. **Coordinate proximity** — haversine distance ≤ 150 m (primary; `haversine_m()` already in compare.py)
2. **Fuzzy name** — `rapidfuzz.token_sort_ratio ≥ 85` on normalised names (fallback; `normalise_name()` already in compare.py)

### Usage

```bash
# Set TRIPADVISOR_API_KEY in .env first, then:
python ta_scraper.py --city seoul --output data/ta_places_seoul.json
python ta_scraper.py --city rome  --output data/ta_places_rome.json

# Smoke test (limit to first 30 IDs found during search phase):
python ta_scraper.py --city seoul --limit 30 --output data/ta_test_seoul.json
```

### Current datasets

| File | City | Status |
|------|------|--------|
| `data/ta_places_seoul.json` | Seoul | pending (run once API key added) |
| `data/ta_places_rome.json` | Rome | pending |

---

## Data Collection (`scraper.py`)

The scraper calls the **Google Maps Places API (New)** — specifically the `textSearch` endpoint at `https://places.googleapis.com/v1/places:searchText`.

### Queries

Seven search queries are run per city, designed to cover the full category distribution of Clip-to-Trip's content (which is heavy on food and cafes, not just landmarks):

| # | Query |
|---|-------|
| 1 | top tourist attractions in {city} |
| 2 | best restaurants in {city} |
| 3 | best cafes coffee shops in {city} |
| 4 | popular markets shopping {city} |
| 5 | nature parks hiking {city} |
| 6 | cultural sites museums {city} |
| 7 | nightlife bars {city} |

Each query returns up to 20 results. Results are deduplicated by `google_place_id`. The final list is sorted descending by **prominence score** and assigned a rank (1 = most prominent).

### Prominence Score

Google's API does not return a ranking. Instead, each place gets a composite score:

```
prominence = rating × log10(user_ratings_total + 1)
```

This rewards places that are both highly rated *and* widely reviewed — a place with a 4.8 rating and 200 reviews scores lower than one with a 4.5 rating and 50,000 reviews.

### Output fields per place

| Field | Description |
|-------|-------------|
| `google_place_id` | Google Maps place ID — primary match key |
| `name` | Display name (English) |
| `address` | Formatted address |
| `latitude` / `longitude` | Coordinates from the API |
| `rating` | 0–5 star rating |
| `review_count` | Total number of user ratings |
| `price_tier` | Free / $ / $$ / $$$ / $$$$ (from API's `priceLevel`) |
| `primary_type` | Google's primary place type (e.g. "Tourist attraction") |
| `types` | Full list of Google place types |
| `ctc_category` | Mapped to Clip-to-Trip category (see below) |
| `description` | Editorial summary if available |
| `prominence_score` | Computed score used for ranking |
| `ranking` | Rank within the city dataset (1 = most prominent) |

### Category mapping

Google place types are mapped to Clip-to-Trip categories for the category distribution comparison:

| Google type(s) | Clip-to-Trip category |
|----------------|----------------------|
| `tourist_attraction`, `museum`, `historical_landmark`, `cultural_center`, `temple`, `palace`, `place_of_worship` | Cultural Experience |
| `park`, `national_park`, `botanical_garden`, `beach`, `hiking_area` | Nature |
| `cafe`, `coffee_shop`, `bakery`, `dessert_shop`, `tea_house` | Cafe |
| `restaurant`, `food`, `meal_takeaway` | Food |
| `shopping_mall`, `store`, `market`, `clothing_store` | Shopping |
| `night_club`, `bar`, `pub` | Nightlife |
| `amusement_park`, `movie_theater`, `performing_arts_theater`, `spa` | Entertainment |
| `lodging`, `hotel` | Accommodation |

### Authentication

API key is loaded from `.env` in the scraper directory (gitignored). Falls back to the parent pipeline `config.env` if not found. The key requires the **Places API (New)** to be enabled in Google Cloud Console.

### Current datasets

| File | City | Places | All with coordinates |
|------|------|-------:|---------------------:|
| `data/places_seoul.json` | Seoul | 138 | ✓ |
| `data/places_rome.json` | Rome | 133 | ✓ |

---

## Matching (`compare.py`)

### Strategy: place ID only

Matching uses **only `google_place_id` exact lookup** — no fuzzy string matching, no coordinate proximity. A Clip-to-Trip place is considered matched if and only if its stored `google_place_id` appears in the Google Maps reference dataset.

This is intentional: proximity and fuzzy matching produce false positives at scale (e.g. generic café names matching the wrong place). Since the pipeline already geocodes every place via Google and stores the canonical `google_place_id`, the exact match is both more reliable and more meaningful.

### Clip-to-Trip data source

| City | MongoDB collection | Filter |
|------|--------------------|--------|
| Seoul | `places` | `location_enrichment.verified == True` AND `is_korea == True` |
| Rome | `places_italy` | `location_enrichment.verified == True` |

Note: the `places_korea` collection is currently empty. Seoul data lives in the general `places` collection with `is_korea: True`.

### Three-tier classification

Each Clip-to-Trip place is classified into one of three tiers:

| Tier | Definition |
|------|-----------|
| **Mainstream** | Matched to a Google Maps place ranked in the top 50 by prominence score |
| **Niche** | Matched to a Google Maps place ranked 51–200 |
| **Social-exclusive** | No match found in the Google Maps reference dataset |

**What "social-exclusive" means:** the place exists on Google Maps (the pipeline used the API to geocode it), but it was not prominent enough to appear in Google's top-20 results for any of the 7 category search queries. It is primarily discoverable through social media content rather than conventional search.

**Caveat:** the reference dataset contains only 133–138 places per city (7 queries × 20 results, after deduplication). This means the niche tier (rank 51–200) is mostly empty because there are fewer than 200 reference places. Expanding to ~300 places per city would give the niche tier more room to populate.

---

## Output

### Figures (4 total)

Generated in `results/figures/` and intended for direct inclusion in `evaluation.typ`.

| File | Content |
|------|---------|
| `ta_fig_1_tier_classification.png` | Stacked bar: % Mainstream / Niche / Social-exclusive per city |
| `ta_fig_2_category_distribution.png` | Side-by-side % bar: Clip-to-Trip vs. Google Maps category breakdown |
| `ta_fig_3_rank_histogram.png` | Histogram of Google Maps ranks for matched Clip-to-Trip places |
| `ta_fig_4_cost_tier_heatmap.png` | Heatmap: Clip-to-Trip `estimated_cost` vs. Google Maps `price_tier` (matched places only) |

### Summary JSON

`results/summary.json` contains all computed metrics: tier counts and percentages, category distributions for both datasets, rankings of matched places, and the cost-tier cross-tabulation.

### Copying figures to the thesis

```bash
cp results/figures/*.png \
  ../../../thesis-paper/typst-version/aio-studi-and-thesis/assets/images/
```

Then uncomment the `#figure(...)` blocks in `evaluation.typ` and replace the `// TODO` placeholders with the actual numbers.

---

## Current Results

| City | Clip-to-Trip places | Mainstream (top-50) | Niche (51–200) | Social-exclusive |
|------|--------------------:|--------------------:|---------------:|-----------------:|
| Seoul | 294 | 9.2% | 0.0% | **90.8%** |
| Rome | 1,070 | 40.7% | 0.7% | **58.5%** |

---

## Running the pipeline

```bash
cd pipeline/tripadvisor_comparison
pip install -r requirements.txt

# Collect Google Maps data
python scraper.py --city seoul --output data/places_seoul.json
python scraper.py --city rome  --output data/places_rome.json

# Run comparison (reads MongoDB via .env / ../config.env)
python compare.py \
  --gm-seoul data/places_seoul.json \
  --gm-rome  data/places_rome.json \
  --output   results/

# Copy figures to thesis assets
cp results/figures/*.png \
  ../../../thesis-paper/typst-version/aio-studi-and-thesis/assets/images/
```
