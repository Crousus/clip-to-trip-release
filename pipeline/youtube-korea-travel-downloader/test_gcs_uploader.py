#!/usr/bin/env python3
"""
Test script for GCS uploader functionality
Tests the Google Cloud Storage integration
"""

import os
import sys
from gcs_uploader import GCSUploader


def test_gcs_uploader():
    """Test the GCS uploader functionality"""
    
    print("Testing GCS Uploader...")
    print("=" * 50)
    
    # Check if bucket name is provided
    bucket_name = os.getenv('GCS_BUCKET_NAME', "your-gcs-bucket-name")
    if not bucket_name:
        print("Error: GCS_BUCKET_NAME environment variable not set")
        print("Please set it to your GCS bucket name:")
        print("export GCS_BUCKET_NAME='your-bucket-name'")
        return False
    
    # Check if credentials file exists
    credentials_path = os.getenv('GCS_CREDENTIALS_PATH', 'cloud-key.json')
    if not os.path.exists(credentials_path):
        print(f"Error: GCS credentials file not found: {credentials_path}")
        print("Please ensure the service account JSON file exists or set GCS_CREDENTIALS_PATH")
        return False
    
    try:
        # Initialize GCS uploader
        print(f"1. Initializing GCS uploader for bucket: {bucket_name}")
        credentials_path = os.getenv('GCS_CREDENTIALS_PATH', 'cloud-key.json')
        print(f"   Using credentials file: {credentials_path}")
        uploader = GCSUploader(bucket_name, credentials_path=credentials_path, make_public=False)
        print("   [OK] GCS uploader initialized successfully")
        
        # Test 2: List existing videos
        print("\n2. Listing existing videos in bucket...")
        videos = uploader.list_videos(limit=5)
        print(f"   Found {len(videos)} videos in bucket")
        
        if videos:
            print("   Recent videos:")
            for video in videos[:3]:  # Show first 3
                print(f"   - {video['video_id']}: {video['public_url']}")
        
        # Test 3: Check if we have any processed videos to test with
        print("\n3. Looking for test videos...")
        processed_dir = "downloads/processed"
        if os.path.exists(processed_dir):
            video_files = [f for f in os.listdir(processed_dir) if f.endswith('.mp4')]
            if video_files:
                test_video = os.path.join(processed_dir, video_files[0])
                video_id = os.path.splitext(video_files[0])[0].replace('_processed', '')
                print(f"   Found test video: {test_video}")
                
                # Test 4: Upload video
                print(f"\n4. Uploading test video {video_id}...")
                result = uploader.upload_video(
                    test_video, 
                    video_id,
                    metadata={
                        'test_upload': 'true',
                        'tested_at': '2025-10-08'
                    }
                )
                
                if result['success']:
                    print("   [OK] Video upload successful!")
                    print(f"   GCS path: {result['gcs_path']}")
                    if result.get('public_url'):
                        print(f"   Public URL: {result['public_url']}")
                    else:
                        print("   Public URL: Not available (permissions required)")
                    print(f"   File size: {result['file_size'] / (1024*1024):.2f} MB")
                    
                    # Test 5: Get video URL
                    print(f"\n5. Testing video URL retrieval...")
                    url = uploader.get_video_url(video_id)
                    if url:
                        print(f"   [OK] Retrieved URL: {url}")
                    else:
                        print("   [WARNING] Could not retrieve video URL")
                    
                    # Test 6: Delete test video
                    print(f"\n6. Cleaning up test video...")
                    if uploader.delete_video(video_id):
                        print("   [OK] Test video deleted successfully")
                    else:
                        print("   [WARNING] Failed to delete test video")
                        
                else:
                    print(f"   [ERROR] Video upload failed: {result['error']}")
                    return False
            else:
                print("   No processed video files found in downloads/processed/")
                print("   Run the video processor first to create test files")
                return False
        else:
            print("   Processed directory not found")
            print("   Run the video processor first to create the directory structure")
            return False
        
        print("\n" + "=" * 50)
        print("[SUCCESS] All GCS tests passed! Uploader is working correctly.")
        return True
        
    except Exception as e:
        print(f"[ERROR] GCS test failed: {e}")
        print("\nMake sure you have:")
        print("1. Set GCS_BUCKET_NAME environment variable")
        print("2. Set up Google Cloud service account credentials")
        print("3. Place service account JSON file as 'cloud-key.json' or set GCS_CREDENTIALS_PATH")
        print("4. The bucket exists and is accessible")
        print("5. The service account has Storage Admin or Storage Object Admin permissions")
        return False


if __name__ == "__main__":
    success = test_gcs_uploader()
    if not success:
        sys.exit(1)
