# Configuration file for Manifest Video Analyzer
# Copy this file to config.py and modify the values as needed

# Authentication files
STORAGE_CREDENTIALS_FILE = "storage-credentials.json"
FIREBASE_CREDENTIALS_FILE = "firebase-credentials.json"

# GCS Configuration
GCS_BUCKET_NAME = "travel-buddy-videos"  # Change this to your bucket name
GCS_VIDEO_FOLDER = "videos"  # Folder within bucket where videos are stored

# Video Manifest Configuration
VIDEO_MANIFEST_PATH = "youtube-korea-travel-downloader/downloads/manifests/video_manifest.json"

# Analysis Results Manifest Configuration
ANALYSIS_MANIFEST_PATH = "youtube-korea-travel-downloader/downloads/manifests/analysis_manifest.json"
ANALYSIS_MANIFEST_BACKUP_PATH = "youtube-korea-travel-downloader/downloads/manifests/analysis_manifest_backup.json"

# Processing Configuration
MAX_VIDEOS_TO_PROCESS = 10  # Set to None to process all videos
PROCESSING_DELAY = 0.5  # Delay between video processing (seconds)
SKIP_ALREADY_PROCESSED = True  # Skip videos that already have analysis results
ENABLE_FIRESTORE = True  # Set to False to disable Firestore operations (manifest-only mode)

# Gemini Configuration
GEMINI_MODEL_NAME = "gemini-2.5-pro-preview-03-25"
GEMINI_TEMPERATURE = 0.2
GEMINI_TOP_P = 0.95
GEMINI_TOP_K = 40

# Firestore Configuration
FIRESTORE_COLLECTION_PLACES = "places"
FIRESTORE_COLLECTION_VIDEOS = "instagram_videos"  # For storing video metadata

# Optional: Environment variables
GOOGLE_CLOUD_PROJECT = None  # Will use project from credentials if None
GOOGLE_CLOUD_LOCATION = "us-central1"
