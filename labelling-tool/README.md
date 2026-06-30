# Labelling tool

The single-screen tool we used to check geocoding accuracy by hand. For each
strict-verified place, the labeller answers one question: does the geocoded
coordinate point to the place the video actually shows or names? The per-record
verdicts become the precision figure reported in the evaluation chapter, and the
tool is the one shown in the chapter's labelling-tool figure.

It is a FastAPI server (`app.py`) that serves a single-page frontend built with
Vite (`src/main.js`, `src/style.css`, and `index.html`). The page walks through a
manifest one video at a time. Each screen shows every place extracted from that
video, flags the sampled ones, and lets the labeller mark each place `correct`,
`partial`, `wrong`, or `unsure`, plus an optional count of places the pipeline
missed.

## Data and outputs

The server reads the six datasets from MongoDB. Each dataset has a places collection
and a video-analyses collection (for example `places_korea_v2` and
`video_analyses_korea_v2`).

It writes two JSONL files per dataset under `planning/`:

- `geocoding_precision_labels/<dataset>.jsonl` holds the per-place verdicts.
- `geocoding_precision_video_meta/<dataset>.jsonl` holds the per-video notes.

These files are the source of truth. The server rebuilds its state from them at
startup, so manual edits hold and the manifest can grow without breaking existing
labels.

## Running it

```bash
npm install
npm run build            # Vite build into static/dist
uvicorn app:app --port 8765
```

Then open the served page in a browser.

## Configuration to change before running

`app.py` carries two values from the original setup that you will need to adjust:

- the path to the pipeline's `config.env` (for the `MONGODB_URI`), which is an
  absolute local path,
- the `S3_SERVING_ENDPOINT`, an internal address used to show a locally stored copy
  of a video when the original is unavailable.

Point both at your own MongoDB and storage before running.
