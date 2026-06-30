#!/usr/bin/env python3
"""
Example script demonstrating resume functionality
Shows how to start, pause, and resume the downloader
"""

import os
import sys
from config import Config
from main import YouTubeKoreaTravelDownloader


def main():
    """Demonstrate resume functionality"""
    
    print("YouTube Korea Travel Downloader - Resume Functionality Demo")
    print("=" * 60)
    
    # Create configuration
    config = Config()
    
    # Configure for demo
    config.max_videos_per_hashtag = 3  # Small number for demo
    config.download_delay = 1  # Faster for demo
    config.hashtag_delay = 2  # Shorter delays for demo
    config.enable_resume = True  # Enable resume functionality
    config.search_pages = 1  # Just 1 page for demo
    config.search_strategies = ['relevance']  # Single strategy for demo
    config.enable_channel_discovery = False  # Disable for demo
    
    print("CONFIGURATION:")
    print(f"✓ Resume enabled: {config.enable_resume}")
    print(f"✓ Progress file: {config.progress_file}")
    print(f"✓ Max videos per hashtag: {config.max_videos_per_hashtag}")
    print(f"✓ Search pages: {config.search_pages}")
    print(f"✓ Total hashtags: {len(config.hashtags)}")
    print()
    
    # Check if progress file exists
    if os.path.exists(config.progress_file):
        print("📁 Found existing progress file!")
        print("The downloader will resume from where it left off.")
        print()
        
        # Show progress summary
        try:
            from progress_manager import ProgressManager
            progress_manager = ProgressManager(config.progress_file)
            print("CURRENT PROGRESS:")
            print(progress_manager.get_progress_summary())
            print()
        except Exception as e:
            print(f"Could not load progress details: {e}")
            print()
    else:
        print("📁 No existing progress file found.")
        print("This will be a fresh start.")
        print()
    
    # Ask user what to do
    print("What would you like to do?")
    print("1. Start/Resume downloading")
    print("2. Clear progress and start fresh")
    print("3. Show progress only")
    print("4. Exit")
    
    choice = input("\nEnter your choice (1-4): ").strip()
    
    if choice == "1":
        print("\n🚀 Starting/Resuming downloader...")
        try:
            downloader = YouTubeKoreaTravelDownloader(config)
            downloader.run()
            print("\n✅ Download completed!")
        except KeyboardInterrupt:
            print("\n⏸️ Download paused by user (Ctrl+C)")
            print("Progress has been saved. Run the script again to resume.")
        except Exception as e:
            print(f"\n❌ Error occurred: {e}")
            print("Progress has been saved. Run the script again to resume.")
            
    elif choice == "2":
        print("\n🗑️ Clearing progress...")
        try:
            downloader = YouTubeKoreaTravelDownloader(config)
            downloader.clear_progress()
            print("✅ Progress cleared! Next run will start from the beginning.")
        except Exception as e:
            print(f"❌ Error clearing progress: {e}")
            
    elif choice == "3":
        print("\n📊 Current Progress:")
        try:
            from progress_manager import ProgressManager
            progress_manager = ProgressManager(config.progress_file)
            print(progress_manager.get_progress_summary())
        except Exception as e:
            print(f"❌ Could not load progress: {e}")
            
    elif choice == "4":
        print("\n👋 Goodbye!")
        sys.exit(0)
        
    else:
        print("\n❌ Invalid choice. Please run the script again.")


if __name__ == "__main__":
    main()
