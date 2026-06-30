#!/usr/bin/env python3
"""
Test script for video processor functionality
Tests the ffmpeg integration without downloading videos
"""

import os
import sys
from video_processor import VideoProcessor


def test_video_processor():
    """Test the video processor functionality"""
    
    print("Testing Video Processor...")
    print("=" * 50)
    
    # Create test output directory
    test_dir = "test_output"
    os.makedirs(test_dir, exist_ok=True)
    
    # Initialize video processor
    processor = VideoProcessor(test_dir)
    
    # Test 1: Check ffmpeg availability
    print("1. Checking ffmpeg availability...")
    if processor.check_ffmpeg_available():
        print("   [OK] ffmpeg is available")
    else:
        print("   [ERROR] ffmpeg is not available")
        print("   Please install ffmpeg to use video processing")
        return False
    
    # Test 2: Check if we have any existing videos to test with
    print("\n2. Looking for test videos...")
    downloads_dir = "downloads/videos"
    if os.path.exists(downloads_dir):
        video_files = [f for f in os.listdir(downloads_dir) if f.endswith('.mp4')]
        if video_files:
            test_video = os.path.join(downloads_dir, video_files[0])
            print(f"   Found test video: {test_video}")
            
            # Test 3: Get video info
            print("\n3. Getting video information...")
            video_info = processor.get_video_info(test_video)
            print(f"   Original resolution: {video_info['width']}x{video_info['height']}")
            print(f"   Original FPS: {video_info['fps']:.2f}")
            print(f"   Duration: {video_info['duration']:.2f} seconds")
            print(f"   File size: {video_info['size'] / (1024*1024):.2f} MB")
            
            # Test 4: Process video
            print("\n4. Processing video...")
            video_id = os.path.splitext(video_files[0])[0]
            result = processor.process_video(test_video, video_id)
            
            if result['success']:
                print("   [OK] Video processing successful!")
                print(f"   Processed file: {result['processed_path']}")
                print(f"   Compression ratio: {result['compression_ratio']:.1f}%")
                print(f"   Processed resolution: {result['processed_info']['width']}x{result['processed_info']['height']}")
                print(f"   Processed FPS: {result['processed_info']['fps']:.2f}")
                print(f"   Processed size: {result['processed_info']['size'] / (1024*1024):.2f} MB")
            else:
                print(f"   [ERROR] Video processing failed: {result['error']}")
                return False
        else:
            print("   No video files found in downloads/videos/")
            print("   Run the downloader first to get some test videos")
            return False
    else:
        print("   Downloads directory not found")
        print("   Run the downloader first to create the directory structure")
        return False
    
    print("\n" + "=" * 50)
    print("[SUCCESS] All tests passed! Video processor is working correctly.")
    return True


if __name__ == "__main__":
    success = test_video_processor()
    if not success:
        sys.exit(1)
