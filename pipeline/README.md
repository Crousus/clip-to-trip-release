# Pipeline

The Clip-to-Trip data pipeline. It turns short-form travel videos into verified,
geocoded place records in MongoDB. The pipeline is region-agnostic: the
country-specific parts, such as search terms and geocoding providers, are
configuration rather than code. We ran it for Switzerland, South Korea, and Italy.

Each stage is a separate module with its own `requirements.txt`. Stages communicate
through MongoDB, not through direct calls, so a stage can run on its own once the
previous one has written its fields. A local JSON manifest mirrors the processing
state of each video, which lets a run resume after an interruption without
reprocessing.

## Stages and modules

| Order | Module | Stage | What it does |
|---|---|---|---|
| 1 | `youtube-korea-travel-downloader/` | Collection | Searches the YouTube Data API for short travel videos, downloads them with yt-dlp, normalises them with FFmpeg, and uploads them to Google Cloud Storage. |
| 2 | `gemini_analyzer/` | Extraction | Sends each video to Gemini through Vertex AI and stores one JSON place record per location it finds. The prompt is in `prompts.py`. |
| 3 | `new-location-agent/` | Geocoding | Builds a search query per place, queries Google Places and Kakao Local, then lets an LLM choose the best candidate and rate its confidence. Coordinates come from a map service, never from the model. |
| 4 | `image_retriever/` | Image enrichment | Fetches photos for verified places from the Google Places API (Italy and Switzerland). |
| 4 | `kakao_scraper/` | Image enrichment | A Selenium scraper that fetches place images from Kakao for Korean locations, where Google coverage is thinner. |
| 5 | `vector-db/` | Indexing | Embeds place descriptions and writes them to a Pinecone index for the frontend's semantic search. A ChromaDB path is also present. |
| - | `mongodb-setup/` | Storage | A docker-compose file that starts MongoDB and mongo-express. |
| - | `common/` | Shared | Database clients (`clients.py`) and a config loader (`config_loader.py`) used across modules. |
| - | `tripadvisor_comparison/` | Evaluation input | Scrapes the TripAdvisor reference lists and computes the corpus summary the evaluation reads. See its `DOCUMENTATION.md`. |

## Per-country entry scripts

Each stage has one entry script per country. For example:

- Collection: `korea_downloader.py`, `italy_downloader.py`, `switzerland_downloader.py`
- Extraction: `run_korea_analyzer.py`, `run_italy_analyzer.py`, `run_switzerland_analyzer.py`
- Geocoding: `run_korea_agent.py`, `run_italy_agent.py`, `run_switzerland_agent.py`

Adding a region means adding its search terms and an entry script, not changing the
stage logic.

## Configuration

Copy `config.env.example` to `config.env` and fill in the values. The template groups
them by service:

- **MongoDB**: `MONGODB_URI`, or the separate `MONGO_HOST` / `MONGO_PORT` /
  `MONGO_USERNAME` / `MONGO_PASSWORD` / `MONGO_DATABASE` parts.
- **Google Cloud**: `GOOGLE_CLOUD_PROJECT`, `GOOGLE_CLOUD_LOCATION`,
  `GOOGLE_API_KEY_PLACES`, and the service-account path
  `GOOGLE_APPLICATION_CREDENTIALS`.
- **YouTube**: `YOUTUBE_CLIENT_SECRET`.
- **Storage**: `GCS_BUCKET_NAME`, `GCS_VIDEO_FOLDER`.
- **Vector index**: the `CHROMA_*` settings and `DEDUPLICATION_DISTANCE_METERS`.

No real keys ship with the repository. The example project ID, bucket name, and
local password are placeholders. Replace them with your own.

## Running the pipeline

1. Start MongoDB: `docker compose -f mongodb-setup/docker-compose.yml up -d`.
2. Install each module's dependencies from its `requirements.txt`.
3. Run the stages in order for a country, using the entry scripts above.

## Module notes

Several modules carry their own documentation:
`new-location-agent/README.md`, `vector-db/README.md`, `mongodb-setup/README.md`,
`youtube-korea-travel-downloader/README.md`, the two `gemini_analyzer/README_*.md`
files, and `tripadvisor_comparison/DOCUMENTATION.md`.
