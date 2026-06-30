# Clip-to-Trip

Companion code for the master's thesis *Clip-to-Trip: Curating Travel Advice
Based on Short Videos from Social Media* (Johannes Wenz, University of
St. Gallen, 2026).

Clip-to-Trip turns short-form travel videos into a structured, geocoded set of
places a traveller can search and map. It collects videos, extracts the places
shown in them with a Vision-Language Model, grounds those places to real
coordinates through external map services, stores the result, and serves it
through a map-centred web interface. The pipeline is region-agnostic. We ran it
for Switzerland, South Korea, and Italy.

This repository holds the code behind the thesis. It does not contain the thesis
text, the collected videos, or any credentials.

## Repository layout

| Directory | What it holds |
|-----------|---------------|
| `pipeline/` | The data pipeline: collection, extraction, geocoding, image enrichment, storage, and vector indexing. The TripAdvisor comparison code used in the evaluation sits here too. |
| `frontend/` | The Next.js web interface: map view, Inspire Feed, and text and semantic search. |
| `evaluation/` | The analysis scripts that produce every number and figure in the evaluation chapter, with their cached result files. |
| `labelling-tool/` | The single-screen web app we used to manually validate geocoded places. |

## How the pipeline works

The pipeline runs as a set of per-country scripts. Each stage reads from and
writes to MongoDB, so a stage can run on its own once the previous one has filled
its fields.

1. **Collection** (`pipeline/youtube-korea-travel-downloader/`). We search the
   YouTube Data API for short travel videos using country-specific keywords and
   hashtags. We download them with yt-dlp, normalise them with FFmpeg, and upload
   them to Google Cloud Storage.
2. **Multimodal extraction** (`pipeline/gemini_analyzer/`). We send each video to
   Google Gemini through Vertex AI with a structured prompt, and store one JSON
   record per place it finds. The prompt lives in `prompts.py`.
3. **Geocoding** (`pipeline/new-location-agent/`). For each extracted place we
   build a search query, query Google Places and (for Korea) Kakao Local, and let
   an LLM pick the best candidate and rate its confidence. Coordinates always come
   from a map service, never from the model.
4. **Image enrichment** (`pipeline/image_retriever/`). We fetch photos for each
   verified place from the Google Places API and store them in Google Cloud
   Storage.
5. **Storage and indexing** (`pipeline/mongodb-setup/`, `pipeline/vector-db/`).
   Places live in MongoDB. We embed their descriptions into a Pinecone index so
   the frontend can answer natural-language queries.

Each country has its own entry script, such as `run_korea_analyzer.py` for
extraction and `run_italy_agent.py` for geocoding. Shared clients and
configuration sit in `pipeline/common/`.

## Frontend

`frontend/` is a Next.js application. It reads places from MongoDB and Pinecone
through its own API routes, draws them on a Leaflet map over OpenStreetMap tiles,
and links each place back to the video it came from through the Inspire Feed.
Search runs in two modes: a MongoDB text search and a semantic search backed by
Pinecone.

## Evaluation

`evaluation/` reproduces the technical evaluation. `eval_stats.py` reads the
corpus and the TripAdvisor comparison and writes `eval_stats.json`, the single
source for every number in the evaluation chapter. `eval_figures.py` draws the
figures from the same file. The match-audit scripts (the `_*.py` files) build and
apply the place-to-TripAdvisor verdicts that the distinctiveness results rest on.
The TripAdvisor scraping and comparison code itself sits in
`pipeline/tripadvisor_comparison/`.

## Running it

Each module carries its own `requirements.txt`. The pipeline expects:

- a MongoDB instance (`pipeline/mongodb-setup/docker-compose.yml` starts one),
- a Google Cloud project with Vertex AI, the Places API, and a storage bucket,
- a YouTube Data API key, a Kakao REST key for Korea, and a Pinecone index.

Copy `pipeline/config.env.example` to `config.env` and fill in the keys. The
frontend reads its own `.env.local`. Neither real file is in this repository.

## What is not here, and why

- **Videos and corpus data.** We treat the collected videos as a research
  artefact and do not release them. Creator faces, voices, and handles are
  personal data.
- **Credentials.** Every API key, service-account file, and token has been
  removed. Only templates with the expected variable names remain.
- **The Instagram collection path, the orchestration layer, and an internal admin
  tool.** These sit outside what this release documents. The pipeline runs from
  the per-country scripts above.
