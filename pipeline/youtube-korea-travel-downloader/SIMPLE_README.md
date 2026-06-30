# Simple YouTube Korea Travel Video Downloader

A clean, simple Python script that downloads YouTube videos related to Korean travel.

## Features

- **Simple API Key Authentication** - Just set one environment variable
- **Korean Travel Search** - Searches for Korean travel-related videos
- **Video Download** - Downloads videos using yt-dlp
- **Manifest Tracking** - Saves video metadata to JSON file
- **No Boilerplate** - Clean, straightforward code

## Quick Setup

### 1. Install Dependencies
```bash
pip install -r simple_requirements.txt
```

### 2. Get YouTube API Key
1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create/select a project
3. Enable YouTube Data API v3
4. Create credentials → API Key
5. Copy the API key

### 3. Set API Key
```bash
# Windows
set YOUTUBE_API_KEY=your_api_key_here

# Linux/Mac
export YOUTUBE_API_KEY=your_api_key_here
```

### 4. Run Downloader
```bash
python simple_downloader.py
```

## What It Does

1. **Searches** for videos using Korean travel terms:
   - korea travel
   - korea trip
   - seoul travel
   - busan travel
   - jeju travel
   - korean food
   - korean culture
   - korea sightseeing
   - korea tourism
   - visit korea

2. **Downloads** videos to `downloads/videos/` folder

3. **Saves metadata** to `downloads/manifest.json`:
   - Video ID, title, description
   - Channel name, upload date
   - View count, like count, duration
   - Download status

## Output Structure

```
downloads/
├── videos/           # Downloaded video files
└── manifest.json     # Video metadata
```

## Configuration

Edit the script to customize:

```python
# Search terms
SEARCH_TERMS = [
    'korea travel',
    'your custom search'
]

# Max results per search
max_results=20

# Video quality
'format': 'best[height<=720]'
```

## That's It!

No complex configuration, no multiple files, no boilerplate. Just:
1. Set API key
2. Run script
3. Get Korean travel videos

Perfect for quick and simple video downloading!

