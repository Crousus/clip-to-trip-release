"""
Example usage script for YouTube Korea Travel Video Downloader
"""

import os
from config import Config
from main import YouTubeKoreaTravelDownloader


def main():
    """Example usage with custom configuration"""
    
    # Create configuration
    config = Config()
    
    # Set YouTube API key (you can also set YOUTUBE_API_KEY environment variable)
    # config.set_api_key("YOUR_YOUTUBE_API_KEY_HERE")
    
    # Optional: Set proxy if needed
    # config.set_proxy("http://proxy-server:port")
    # config.set_proxy("http://username:password@proxy-server:port")
    
    # Optional: Modify settings
    config.max_videos_per_hashtag = 10  # Reduce for testing
    config.download_delay = 2  # Faster downloads for testing
    config.max_results_per_search = 25  # Reduce API calls for testing
    
    # Create and run downloader
    downloader = YouTubeKoreaTravelDownloader(config)
    
    print("Starting YouTube Korea Travel Video Downloader...")
    print(f"Will search for {len(config.hashtags)} queries")
    print(f"Max videos per query: {config.max_videos_per_hashtag}")
    print(f"Output directory: {config.output_dir}")
    
    try:
        downloader.run()
        
        # Print summary
        manifest = downloader.manifest_manager
        print(f"\nDownload Summary:")
        print(f"Total videos processed: {manifest.get_video_count()}")
        print(f"Successful downloads: {len(manifest.get_successful_downloads())}")
        
        # Export to CSV
        manifest.export_to_csv()
        
    except KeyboardInterrupt:
        print("\nDownload interrupted by user")
    except Exception as e:
        print(f"Error occurred: {e}")


if __name__ == "__main__":
    main()