#!/usr/bin/env python3
"""
Example usage of YouTube Korea Travel Downloader with Video Processing
Demonstrates how to use the enhanced downloader with ffmpeg processing
"""

from main import YouTubeKoreaTravelDownloader
from config import Config


def main():
    """Example usage of the enhanced downloader"""
    
    # Create configuration
    config = Config()
    
    # OAuth2 authentication will be handled automatically using client-secret.json
    
    # Optional: Configure video processing settings
    config.enable_video_processing = True  # Enable ffmpeg processing
    config.target_resolution = (1280, 720)  # 720p resolution
    config.target_fps = 10  # 10 fps frame rate
    config.cleanup_original = True  # Delete original files after processing
    config.crf = 23  # Quality setting (lower = better quality, higher file size)
    config.preset = 'medium'  # Encoding speed vs quality trade-off
    
    # Optional: Configure Google Cloud Storage settings
    config.enable_gcs_upload = True  # Enable uploading to GCS
    config.gcs_bucket_name = "tb-instagram-videos"  # Set your GCS bucket name
    config.gcs_credentials_path = "cloud-key.json"  # Path to service account JSON (optional)
    config.gcs_public_access = True  # Make uploaded videos publicly accessible
    
    # Optional: Configure download settings
    config.max_videos_per_hashtag = 5  # Limit for testing
    config.download_delay = 2  # Seconds between downloads
    config.skip_existing_videos = True  # Skip videos that have already been processed
    
    # Enhanced search settings
    config.max_videos_per_search_term = 800  # Total videos to fetch per search term
    config.search_strategies = ['relevance', 'date']  # Multiple search strategies
    config.enable_channel_discovery = True  # Enable channel discovery
    config.max_videos_per_channel = 10  # Max videos per Korean travel channel
    
    # Resume functionality
    config.enable_resume = True  # Enable resume functionality
    
    # Optional: Set proxy if needed
    # config.set_proxy("http://proxy-server:port")
    
    print("Starting Enhanced YouTube Korea Travel Video Downloader")
    print("=" * 60)
    print("FEATURES:")
    print(f"✓ Video processing enabled: {config.enable_video_processing}")
    print(f"✓ Target resolution: {config.target_resolution}")
    print(f"✓ Target FPS: {config.target_fps}")
    print(f"✓ Cleanup original files: {config.cleanup_original}")
    print(f"✓ GCS upload enabled: {config.enable_gcs_upload}")
    print(f"✓ GCS bucket: {config.gcs_bucket_name}")
    print(f"✓ Skip existing videos: {config.skip_existing_videos}")
    print()
    print("ENHANCED SEARCH:")
    print(f"✓ Search strategies: {config.search_strategies}")
    print(f"✓ Max videos per search term: {config.max_videos_per_search_term}")
    print(f"✓ Total search queries: {len(config.hashtags)}")
    print(f"✓ Channel discovery: {config.enable_channel_discovery}")
    print(f"✓ Max videos per hashtag: {config.max_videos_per_hashtag}")
    print(f"✓ Max videos per channel: {config.max_videos_per_channel}")
    print()
    print("RESUME FUNCTIONALITY:")
    print(f"✓ Resume enabled: {config.enable_resume}")
    print(f"✓ Progress file: {config.progress_file}")
    print("=" * 60)
    print()
    
    try:
        # Create and run downloader
        downloader = YouTubeKoreaTravelDownloader(config)
        downloader.run()
        
        print("\nDownload, processing, and upload completed!")
        print("Check the 'downloads' folder for:")
        print("- manifests/: Video metadata and processing results")
        print("Check your GCS bucket for:")
        print("- processed_videos/: Processed videos (720p, 10fps) uploaded to cloud storage")
        
    except Exception as e:
        print(f"Error: {e}")
        print("\nMake sure you have:")
        print("1. Downloaded client-secret.json from Google Cloud Console")
        print("2. Installed ffmpeg on your system")
        print("3. Installed all required Python packages")
        print("4. Set up Google Cloud Storage bucket and credentials")
        print("5. Set GCS_BUCKET_NAME environment variable or configure in config.py")


if __name__ == "__main__":
    main()
