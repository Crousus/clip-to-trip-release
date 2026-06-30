# YouTube Korea Travel Video Downloader

A Python application that downloads YouTube Shorts/Reels related to Korean travel using the YouTube Data API.

## Features

- **API-based Search**: Uses YouTube Data API v3 for reliable video searching
- **Centralized Configuration**: All settings are managed in a single `config.env` file in the project root.
- **Rich Metadata**: Extracts video ID, upload date, caption, uploader name, views, duration, likes, and more
- **Video Processing**: Automatic ffmpeg processing to 720p resolution and 10fps
- **Smart Duplicate Detection**: Automatically skips videos that have already been processed
- **Cloud Storage**: Automatic upload of processed videos to Google Cloud Storage

## Installation

1. Install Python dependencies:
```bash
pip install -r requirements.txt
```

2. Install ffmpeg on your system (if video processing is enabled):
   - **Windows**: Download from https://ffmpeg.org/download.html or use `choco install ffmpeg`
   - **macOS**: `brew install ffmpeg`
   - **Linux**: `sudo apt install ffmpeg`

3. **Configure the environment:**
   - In the repository root, copy `config.env.example` to `config.env`.
   - Fill in the required values. This service uses the following variables:
     - `YOUTUBE_CLIENT_SECRET`: Path to your YouTube OAuth 2.0 client secrets file.
     - `STORAGE_CREDENTIALS`: Path to your GCP service account JSON file for GCS uploads.
     - `GCS_BUCKET_NAME`: The name of your Google Cloud Storage bucket.
     - ... (and other optional settings as defined in `config.env.example`)

## Usage

To run the downloader, simply execute the `main.py` script from this directory:
```bash
python main.py
```
The script will automatically load the configuration from the root `config.env` file and start the download and processing workflow.

## Configuration

All configuration is now managed via the central `config.env` file. Please refer to the `config.env.example` file in the project root for a full list of available settings and their descriptions. This includes:

- YouTube API credentials
- GCS settings
- Search strategies and limits
- Video processing options
- Resume and delay settings

## Output Structure

```
downloads/
├── videos/           # Original downloaded video files
├── processed/        # Processed videos (720p, 10fps)
├── manifests/        # Metadata files
│   ├── video_manifest.json
│   └── video_manifest.csv
└── downloader.log    # Application logs
```

## Manifest Format

Each video entry in the manifest includes:

- `video_id`: YouTube video ID
- `title`: Video title
- `uploader_name`: Channel name
- `upload_date`: When video was uploaded
- `hashtag`: Hashtag used to find the video
- `views`: View count
- `duration`: Video duration in seconds
- `description`: Video description/caption
- `download_status`: "success" or "failed"
- `processing_status`: "success", "failed", "skipped"
- `url`: Original YouTube URL
- `thumbnail`: Thumbnail URL
- `processed_path`: Path to processed video file
- `original_resolution`: Original video resolution
- `original_fps`: Original video frame rate
- `processed_resolution`: Processed video resolution
- `processed_fps`: Processed video frame rate
- `compression_ratio`: File size reduction percentage
- `gcs_upload_status`: "success", "failed", "skipped"
- `gcs_path`: Google Cloud Storage path (gs://bucket/object)
- `gcs_public_url`: Public URL for accessing the video
- `gcs_uploaded_at`: Timestamp when uploaded to GCS
- `original_deleted`: Whether original file was deleted
- `local_processed_deleted`: Whether local processed file was deleted
- `added_to_manifest`: Timestamp when added

## Proxy Configuration

To use a proxy, set it in the configuration:

```python
config.set_proxy("http://username:password@proxy-server:port")
# or
config.set_proxy("http://proxy-server:port")
```

## Video Processing Configuration

The downloader automatically processes videos with ffmpeg after download:

### Processing Settings
- **Resolution**: Converts to 720p (1280x720)
- **Frame Rate**: Reduces to 10 fps
- **Codec**: Uses H.264 video and AAC audio
- **Quality**: Configurable CRF (Constant Rate Factor)
- **Preset**: Configurable encoding speed vs quality trade-off

### Configuration Options
```python
config.enable_video_processing = True  # Enable/disable processing
config.target_resolution = (1280, 720)  # Target resolution
config.target_fps = 10  # Target frame rate
config.cleanup_original = False  # Remove original files after processing
config.crf = 23  # Quality setting (18-28, lower = better quality)
config.preset = 'medium'  # Encoding preset (ultrafast, fast, medium, slow, veryslow)
config.video_codec = 'libx264'  # Video codec
config.audio_codec = 'aac'  # Audio codec
```

### Processing Results
- Original videos downloaded to `downloads/videos/`
- Videos processed to 720p/10fps using ffmpeg
- Processed videos uploaded to Google Cloud Storage
- Original and processed files deleted locally after successful upload
- Processing metadata tracked in manifest files
- Compression ratio calculated and logged

## Google Cloud Storage Integration

The enhanced downloader automatically uploads processed videos to Google Cloud Storage:

### Workflow
1. **Download**: Video downloaded from YouTube
2. **Process**: Video processed to 720p/10fps using ffmpeg
3. **Upload**: Processed video uploaded to GCS bucket
4. **Cleanup**: Local files deleted after successful upload
5. **Track**: All metadata saved to manifest files

### Configuration
```python
# Enable GCS upload
config.enable_gcs_upload = True
config.gcs_bucket_name = "your-bucket-name"
config.gcs_credentials_path = "path/to/service-account.json"  # Optional
config.gcs_public_access = True  # Make videos publicly accessible
```

### Environment Variables
```bash
export GCS_BUCKET_NAME="your-bucket-name"
export GCS_CREDENTIALS_PATH="path/to/service-account.json"  # Optional
```

### GCS Bucket Structure
```
your-bucket/
└── processed_videos/
    ├── video_id_1.mp4
    ├── video_id_2.mp4
    └── ...
```

### File Management
- **Original videos**: Deleted after successful processing
- **Processed videos**: Deleted after successful GCS upload
- **Manifest files**: Kept locally with all metadata and GCS URLs

## Enhanced Search Capabilities

The downloader now uses multiple strategies to find as many Korean travel activities as possible:

### 🔍 **Multi-Strategy Search**
- **Relevance**: Finds most relevant Korean travel content
- **Date**: Discovers recent Korean travel videos
- **View Count**: Captures popular Korean travel content
- **Customizable**: Add your own search strategies

### 📄 **Advanced Pagination Support**
- **Deep Results**: Searches up to 800 videos per search term using page tokens
- **Comprehensive Coverage**: Up to 800 results per search query (16+ pages × 50 per page)
- **No Duplicates**: Automatically filters out duplicate videos across strategies
- **Page Token Management**: Properly handles YouTube API pagination tokens
- **Progress Tracking**: Tracks current page and total pages searched

### 🏢 **Channel Discovery**
- **Korean Travel Channels**: Explores dedicated Korean travel channels
- **Content Filtering**: Only processes Korean travel-related videos from channels
- **Additional Coverage**: Finds content that might not appear in general searches

### 🌏 **Expanded Search Queries**
The system now searches for:
- **General**: Korea travel, visit Korea, Korea tourism
- **Cities**: Seoul, Busan, Jeju, Incheon, Daegu, Daejeon, Gwangju, Ulsan, Suwon
- **Activities**: Korean food, culture, spa, shopping, nightlife, festivals
- **Nature**: Mountains, hiking, beaches, islands, national parks
- **Transportation**: Subway, bus, train, airport, accommodation
- **Korean Language**: 한국여행, 서울여행, 부산여행, 제주여행, 한국음식, 한국문화
- **Locations**: Myeongdong, Hongdae, Gangnam, Insadong, Gyeongbokgung, Namsan Tower
- **Seasonal**: Spring, summer, winter, cherry blossom season
- **Travel Tips**: Budget travel, backpacking, solo travel, itineraries

### ⚙️ **Configuration Options**
```python
# Search depth and strategies
config.max_videos_per_search_term = 800  # Total videos per search term
config.search_strategies = ['relevance', 'date', 'viewCount']  # Multiple strategies
config.max_results_per_search = 50  # Results per API call (max allowed)

# Channel discovery
config.enable_channel_discovery = True  # Enable channel exploration
config.max_videos_per_channel = 15  # Max videos per Korean travel channel

# Extended time range
config.published_after = '2022-01-01T00:00:00Z'  # Search from 2022 onwards
```

### 📊 **Expected Results**
With enhanced search capabilities, you can expect to find:
- **40,000+ unique videos** per run (50+ search terms × 800 videos each)
- **Comprehensive coverage** of Korean travel activities
- **Recent content** from the past 2+ years
- **Popular content** with high engagement
- **Hidden gems** from dedicated Korean travel channels
- **Deep pagination** reaching far into search results

## Resume Functionality

The downloader now includes intelligent resume functionality to handle rate limits and interruptions:

### 🔄 **How It Works**
1. **Progress Tracking**: Automatically saves progress to `downloads/progress.json`
2. **Session Management**: Tracks current phase (hashtag search or channel discovery)
3. **Position Memory**: Remembers exactly where the process was interrupted
4. **Automatic Resume**: When restarted, continues from the exact stopping point
5. **Error Recovery**: Saves progress even when errors occur

### 📊 **Progress Tracking**
The system tracks:
- **Current Phase**: Hashtag search or channel discovery
- **Hashtag Progress**: Which hashtags have been completed
- **Channel Progress**: Which channels have been explored
- **Video Statistics**: Found, processed, skipped, and failed counts
- **Session Information**: Start time, last update, session ID

### ⚙️ **Configuration**
```python
# Enable resume functionality (default: True)
config.enable_resume = True

# Progress file location (default: downloads/progress.json)
config.progress_file = "downloads/progress.json"
```

### 🚀 **Usage Examples**

**Starting Fresh:**
```python
config = Config()
config.enable_resume = True
downloader = YouTubeKoreaTravelDownloader(config)
downloader.run()  # Starts from beginning
```

**Resuming After Interruption:**
```python
config = Config()
config.enable_resume = True
downloader = YouTubeKoreaTravelDownloader(config)
downloader.run()  # Automatically resumes from where it left off
```

**Clearing Progress:**
```python
downloader = YouTubeKoreaTravelDownloader(config)
downloader.clear_progress()  # Clears progress file
downloader.run()  # Starts fresh
```

### 📁 **Progress File Structure**
```json
{
  "session_id": "20240108_143022",
  "started_at": "2024-01-08T14:30:22",
  "last_updated": "2024-01-08T15:45:33",
  "current_phase": "hashtag_search",
  "hashtag_progress": {
    "current_index": 15,
    "completed_hashtags": ["koreatravel", "seoul travel", ...],
    "total_hashtags": 50,
    "videos_found": 1250,
    "videos_processed": 980,
    "videos_skipped": 270
  },
  "channel_progress": {
    "current_index": 0,
    "completed_channels": [],
    "total_channels": 6
  },
  "total_stats": {
    "total_videos_found": 1250,
    "total_videos_processed": 980,
    "total_videos_skipped": 270,
    "total_videos_failed": 0
  }
}
```

### 🎯 **Benefits**
- **Rate Limit Handling**: Pause when hitting API limits, resume later
- **Long-Running Processes**: Safely run for hours/days with interruptions
- **Error Recovery**: Automatically recover from network issues or crashes
- **Progress Visibility**: Always know exactly where you are in the process
- **No Duplicate Work**: Never reprocess completed hashtags or channels

### 🔧 **Demo Script**
Use `resume_demo.py` to see resume functionality in action:
```bash
python resume_demo.py
```

This script demonstrates:
- Starting fresh downloads
- Resuming interrupted downloads
- Clearing progress
- Viewing current progress

## Duplicate Detection

The downloader automatically skips videos that have already been processed:

### How It Works
1. **Manifest Check**: Before processing each video, the system checks if the video ID exists in the manifest
2. **Smart Skipping**: Videos that have already been downloaded, processed, or uploaded are automatically skipped
3. **Progress Tracking**: Shows how many videos were skipped vs. newly processed
4. **Configurable**: Can be disabled if you want to reprocess all videos

### Configuration
```python
# Enable duplicate detection (default: True)
config.skip_existing_videos = True

# Disable duplicate detection (process all videos)
config.skip_existing_videos = False
```

### Benefits
- **Efficiency**: Saves time and bandwidth by not reprocessing existing videos
- **Resume Capability**: Can safely restart the downloader without losing progress
- **Resource Conservation**: Avoids unnecessary API calls and processing

## Korean Travel Search Queries

Default search queries included:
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

## Notes

- **API Key Required**: You must obtain a YouTube Data API v3 key
- **ffmpeg Required**: Video processing requires ffmpeg to be installed on your system
- Videos are automatically processed to 720p resolution and 10fps for efficiency
- Built-in delays help respect API quotas
- Failed downloads and processing are logged but don't stop the process
- Manifest tracks all processed videos, including failures
- No browser required - pure Python implementation

## Requirements

- Python 3.8+
- YouTube Data API v3 key
- ffmpeg (for video processing)
- Internet connection
- Optional: Proxy server

## API Setup

See [API_SETUP.md](API_SETUP.md) for detailed instructions on:
- Getting YouTube Data API key
- Setting up Google Cloud project
- Configuring API credentials
- Managing quotas and limits
