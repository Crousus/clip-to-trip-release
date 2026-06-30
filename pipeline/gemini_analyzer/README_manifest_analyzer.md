# Manifest Video Analyzer

This script analyzes videos from a YouTube downloader manifest JSON file using Google's Gemini AI model via Vertex AI. It extracts travel-related information and stores the results in Firestore.

## Features

- Processes videos from a JSON manifest file instead of querying Firestore
- Configurable authentication files and GCS bucket settings
- Skips already processed videos to avoid duplicates
- Stores both place analysis results and video metadata
- **Creates parallel analysis manifest file** with all analysis results
- Automatic backup of analysis manifest before updates
- Comprehensive error handling and logging

## Setup

1. **Install Dependencies**
   ```bash
   pip install google-cloud-firestore google-cloud-storage google-cloud-aiplatform python-dotenv
   ```

2. **Authentication Files**
   - Place your `storage-credentials.json` file in the same directory
   - Place your `firebase-credentials.json` file in the same directory

3. **Configuration**
   - Copy `config_example.py` to `config.py`
   - Modify the configuration values as needed:
     - `GCS_BUCKET_NAME`: Your Google Cloud Storage bucket name
     - `VIDEO_MANIFEST_PATH`: Path to your video manifest JSON file
     - `MAX_VIDEOS_TO_PROCESS`: Limit number of videos to process (set to `None` for all)
     - Other settings as needed

4. **Environment Variables** (Optional)
   Create a `.env` file with:
   ```
   GOOGLE_CLOUD_PROJECT=your-project-id
   GOOGLE_CLOUD_LOCATION=us-central1
   ```

## Usage

### Full Mode (with Firestore)
```bash
python manifest_analyzer.py
```

### Manifest-Only Mode (no Firestore)
Set `ENABLE_FIRESTORE = False` in the configuration and run:
```bash
python manifest_analyzer.py
```

In manifest-only mode:
- Videos are analyzed using Gemini AI
- Results are saved to the analysis manifest file
- No data is written to Firestore
- Useful for testing, debugging, or when you only want the analysis results

## Configuration Options

### Authentication
- `STORAGE_CREDENTIALS_FILE`: Path to GCS service account credentials
- `FIREBASE_CREDENTIALS_FILE`: Path to Firestore service account credentials

### GCS Settings
- `GCS_BUCKET_NAME`: Name of your GCS bucket containing videos
- `GCS_VIDEO_FOLDER`: Folder within bucket where videos are stored

### Processing Settings
- `MAX_VIDEOS_TO_PROCESS`: Maximum number of videos to process (None = all)
- `PROCESSING_DELAY`: Delay between video processing in seconds
- `SKIP_ALREADY_PROCESSED`: Whether to skip videos already analyzed
- `ENABLE_FIRESTORE`: Set to False to disable Firestore operations (manifest-only mode)

### Analysis Manifest Settings
- `ANALYSIS_MANIFEST_PATH`: Path to save analysis results manifest
- `ANALYSIS_MANIFEST_BACKUP_PATH`: Path for automatic backup of analysis manifest

### Gemini Settings
- `GEMINI_MODEL_NAME`: Gemini model to use
- `GEMINI_TEMPERATURE`: Temperature for response generation
- `GEMINI_TOP_P`: Top-p sampling parameter
- `GEMINI_TOP_K`: Top-k sampling parameter

### Firestore Settings
- `FIRESTORE_COLLECTION_PLACES`: Collection name for place analysis results
- `FIRESTORE_COLLECTION_VIDEOS`: Collection name for video metadata

## Output

The script will:
1. Load videos from the manifest JSON file
2. Filter for successfully processed and uploaded videos
3. Analyze each video using Gemini AI
4. Store place analysis results in the `places` collection
5. Store video metadata in the `instagram_videos` collection
6. **Create/update analysis manifest file** with all analysis results
7. Provide a summary of processing results

### Analysis Manifest File

The script creates a parallel manifest file (`analysis_manifest.json`) that contains:
- Video metadata (ID, title, description, channel)
- Analysis timestamp
- Success/failure status
- Number of places found
- Complete analysis results (for successful analyses)
- Error messages (for failed analyses)
- Video statistics (duration, views, likes)

This manifest serves as:
- **Backup**: Complete record of all analysis results
- **Debugging**: Easy access to analysis results without querying Firestore
- **Resume capability**: Can skip already processed videos based on manifest
- **Analysis**: Can be used for data analysis and reporting

## Video Manifest Format

The script expects a JSON file with video objects containing:
- `video_id`: Unique video identifier
- `title`: Video title
- `description`: Video description
- `channel_title`: YouTube channel name
- `processing_status`: Must be "success"
- `gcs_upload_status`: Must be "success"
- `gcs_path`: GCS path to the video file

## Error Handling

- Invalid JSON responses are automatically fixed using Gemini
- Failed videos are logged but don't stop processing
- Comprehensive error messages for debugging
- Graceful handling of missing or malformed data

## Differences from Original Analyzer

- Uses manifest JSON file instead of Firestore queries
- Processes videos in batch from the manifest
- Stores video metadata for reference
- Configurable processing limits and delays
- Simplified authentication setup
