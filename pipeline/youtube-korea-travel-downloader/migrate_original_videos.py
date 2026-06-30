#!/usr/bin/env python3
"""
Migration script to upload original videos to GCS for existing videos in manifests
Reads from video_manifest_switzerland.json and video_manifest_italy.json
and uploads original videos that haven't been uploaded yet.
"""

import os
import sys
import json
import glob
import logging
import time
from typing import Dict, List, Optional

import yt_dlp

# Add the project root to the system path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import common.config_loader  # This will load the config.env file

from gcs_uploader import GCSUploader
from video_processor import VideoProcessor


def setup_logging():
    """Setup logging configuration"""
    logging.basicConfig(
        level=logging.INFO,
        format='%(asctime)s - %(levelname)s - %(message)s',
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler('migrate_original_videos.log', encoding='utf-8')
        ]
    )
    return logging.getLogger(__name__)


def download_video_from_youtube(
    video_url: str,
    video_id: str,
    videos_dir: str,
    logger: logging.Logger,
    proxy: Optional[str] = None,
    cookies_file: Optional[str] = None
) -> Optional[str]:
    """
    Download video from YouTube using yt-dlp
    
    Args:
        video_url: YouTube video URL
        video_id: YouTube video ID
        videos_dir: Directory where to save the video
        logger: Logger instance
        proxy: Optional proxy configuration
        cookies_file: Optional path to cookies file (defaults to cookies.txt in script directory)
        
    Returns:
        Path to the downloaded video file if successful, None otherwise
    """
    os.makedirs(videos_dir, exist_ok=True)
    
    # Determine cookies file path
    if cookies_file is None:
        # Default to cookies.txt in the same directory as this script
        script_dir = os.path.dirname(os.path.abspath(__file__))
        cookies_file = os.path.join(script_dir, 'cookies.txt')
    
    # Configure yt-dlp options - download best quality available
    ydl_opts = {
        'format': 'best',  # Download best quality available
        'outtmpl': os.path.join(videos_dir, f'{video_id}.%(ext)s'),
        'proxy': proxy if proxy else None,
        'writesubtitles': False,
        'writeautomaticsub': False,
        'ignoreerrors': True,
        'no_warnings': False,
        'quiet': True,  # Reduce output
    }
    
    # Add cookies file if it exists
    if cookies_file and os.path.exists(cookies_file):
        ydl_opts['cookiefile'] = cookies_file
        logger.debug(f"Using cookies file: {cookies_file}")
    elif cookies_file:
        logger.warning(f"Cookies file not found: {cookies_file}, proceeding without cookies")
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            logger.info(f"Downloading video {video_id} from YouTube...")
            ydl.download([video_url])
            
            # Find the downloaded file
            possible_extensions = ['.mp4', '.webm', '.mkv', '.avi', '.mov']
            for ext in possible_extensions:
                potential_file = os.path.join(videos_dir, f'{video_id}{ext}')
                if os.path.exists(potential_file):
                    logger.info(f"Successfully downloaded video {video_id} to {potential_file}")
                    return potential_file
            
            # Fallback: search for any file starting with video_id
            matching_files = glob.glob(os.path.join(videos_dir, f'{video_id}.*'))
            if matching_files:
                logger.info(f"Found downloaded file: {matching_files[0]}")
                return matching_files[0]
            
            logger.error(f"Download completed but file not found for video {video_id}")
            return None
            
    except Exception as e:
        logger.error(f"Error downloading video {video_id}: {e}")
        return None


def load_manifest(manifest_path: str) -> List[Dict]:
    """Load manifest JSON file"""
    if not os.path.exists(manifest_path):
        return []
    
    try:
        with open(manifest_path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception as e:
        logging.error(f"Error loading manifest {manifest_path}: {e}")
        return []


def save_manifest(manifest_path: str, videos: List[Dict]):
    """Save manifest JSON file"""
    try:
        os.makedirs(os.path.dirname(manifest_path), exist_ok=True)
        with open(manifest_path, 'w', encoding='utf-8') as f:
            json.dump(videos, f, indent=2, ensure_ascii=False)
    except Exception as e:
        logging.error(f"Error saving manifest {manifest_path}: {e}")


def process_country_manifest(
    manifest_path: str,
    output_dir: str,
    country_name: str,
    gcs_uploader: GCSUploader,
    video_processor: VideoProcessor,
    logger: logging.Logger,
    proxy: Optional[str] = None,
    download_delay: int = 3
) -> Dict:
    """
    Process a single country manifest: download videos, upload to GCS, then delete locally
    
    Args:
        manifest_path: Path to manifest JSON file
        output_dir: Output directory for downloads
        country_name: Country name for logging
        gcs_uploader: GCS uploader instance
        video_processor: Video processor instance
        logger: Logger instance
        proxy: Optional proxy configuration for downloads
        download_delay: Delay between downloads in seconds
        
    Returns:
        Dict with statistics about the migration
    """
    logger.info(f"Processing manifest: {manifest_path}")
    videos = load_manifest(manifest_path)
    
    if not videos:
        logger.warning(f"No videos found in manifest: {manifest_path}")
        return {
            'total': 0,
            'uploaded': 0,
            'skipped': 0,
            'failed': 0,
            'download_failed': 0
        }
    
    # Step 1: List existing original videos in GCS bucket
    logger.info("Checking GCS bucket for existing original videos...")
    existing_video_ids = gcs_uploader.list_original_videos()
    logger.info(f"Found {len(existing_video_ids)} original videos already in GCS bucket")
    
    stats = {
        'total': len(videos),
        'uploaded': 0,
        'skipped': 0,
        'failed': 0,
        'download_failed': 0
    }
    
    videos_dir = os.path.join(output_dir, 'videos')
    os.makedirs(videos_dir, exist_ok=True)
    
    # Process each video
    for i, video in enumerate(videos):
        video_id = video.get('video_id')
        if not video_id:
            logger.warning(f"Skipping video without video_id: {video.get('title', 'Unknown')}")
            stats['skipped'] += 1
            continue
        
        # Check if already uploaded (check both manifest status and GCS bucket)
        if video.get('original_gcs_upload_status') == 'success':
            logger.info(f"Video {video_id} already uploaded (per manifest), skipping")
            stats['skipped'] += 1
            continue
        
        if video_id in existing_video_ids:
            logger.info(f"Video {video_id} already exists in GCS bucket, skipping")
            # Update manifest to reflect this (path will be in video_original/{country}/ folder)
            videos[i].update({
                'original_gcs_upload_status': 'success',
                'original_gcs_path': f"gs://{gcs_uploader.bucket_name}/video_original/{country_name.lower()}/{video_id}",
                'original_gcs_uploaded_at': 'migration_skipped_existing'
            })
            save_manifest(manifest_path, videos)
            stats['skipped'] += 1
            continue
        
        video_url = video.get('url', f"https://www.youtube.com/watch?v={video_id}")
        logger.info(f"Processing video {i+1}/{len(videos)}: {video_id} - {video.get('title', 'Unknown')[:50]}...")
        
        # Download video from YouTube
        downloaded_file = download_video_from_youtube(
            video_url,
            video_id,
            videos_dir,
            logger,
            proxy
        )
        
        if not downloaded_file:
            logger.error(f"Failed to download video {video_id}")
            videos[i].update({
                'original_gcs_upload_status': 'failed',
                'original_gcs_upload_error': 'Download failed'
            })
            save_manifest(manifest_path, videos)
            stats['download_failed'] += 1
            continue
        
        try:
            # Get original video info
            original_video_info = video_processor.get_video_info(downloaded_file)
            
            # Upload original video to GCS
            logger.info(f"Uploading original video {video_id} to GCS...")
            upload_result = gcs_uploader.upload_original_video(
                downloaded_file,
                video_id,
                metadata={
                    'title': video.get('title', ''),
                    'channel_title': video.get('channel_title', ''),
                    'published_at': video.get('published_at', ''),
                    'view_count': video.get('view_count', 0),
                    'duration': video.get('duration', 0),
                    'search_query': video.get('query', ''),
                    'original_resolution': f"{original_video_info['width']}x{original_video_info['height']}",
                    'original_fps': str(original_video_info['fps']),
                    'original_size': str(original_video_info['size'])
                }
            )
            
            if upload_result['success']:
                # Delete local file after successful upload
                try:
                    os.remove(downloaded_file)
                    logger.info(f"Deleted local file: {downloaded_file}")
                except Exception as e:
                    logger.warning(f"Failed to delete local file {downloaded_file}: {e}")
                
                # Update video info in manifest
                videos[i].update({
                    'original_gcs_upload_status': 'success',
                    'original_gcs_path': upload_result['gcs_path'],
                    'original_gcs_public_url': upload_result['public_url'],
                    'original_gcs_uploaded_at': upload_result['uploaded_at']
                })
                
                # Save manifest after each successful upload
                save_manifest(manifest_path, videos)
                
                logger.info(f"Successfully uploaded and cleaned up video {video_id}")
                stats['uploaded'] += 1
            else:
                # Upload failed, but keep the file for potential retry
                videos[i].update({
                    'original_gcs_upload_status': 'failed',
                    'original_gcs_upload_error': upload_result.get('error', 'Unknown error')
                })
                save_manifest(manifest_path, videos)
                
                logger.error(f"Failed to upload original video {video_id}: {upload_result.get('error')}")
                stats['failed'] += 1
                
        except Exception as e:
            logger.error(f"Error processing video {video_id}: {e}")
            videos[i].update({
                'original_gcs_upload_status': 'failed',
                'original_gcs_upload_error': str(e)
            })
            save_manifest(manifest_path, videos)
            stats['failed'] += 1
            
            # Try to clean up downloaded file even on error
            try:
                if os.path.exists(downloaded_file):
                    os.remove(downloaded_file)
            except Exception:
                pass
        
        # Add delay between downloads to avoid rate limiting
        if i < len(videos) - 1:  # Don't delay after last video
            logger.info(f"Waiting {download_delay} seconds before next download...")
            time.sleep(download_delay)
    
    return stats


def main():
    """Main migration function"""
    logger = setup_logging()
    logger.info("Starting migration of original videos to GCS")
    
    # Load configuration from environment
    gcs_bucket_name = os.getenv("GCS_BUCKET_NAME")
    gcs_credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    gcs_public_access = os.getenv("GCS_PUBLIC_ACCESS", "true").lower() == "true"
    proxy = os.getenv("PROXY", None)
    download_delay = int(os.getenv("DOWNLOAD_DELAY", "3"))
    
    if not gcs_bucket_name:
        logger.error("GCS_BUCKET_NAME environment variable not set")
        sys.exit(1)
    
    # Base directory for downloads
    base_output_dir = os.getenv("OUTPUT_DIR", os.path.join(os.path.dirname(__file__), "downloads"))
    
    # Initialize GCS uploader (will be reused for both countries)
    try:
        gcs_uploader_switzerland = GCSUploader(
            bucket_name=gcs_bucket_name,
            credentials_path=gcs_credentials_path,
            logger=logger,
            make_public=gcs_public_access,
            country_name="Switzerland"
        )
        gcs_uploader_italy = GCSUploader(
            bucket_name=gcs_bucket_name,
            credentials_path=gcs_credentials_path,
            logger=logger,
            make_public=gcs_public_access,
            country_name="Italy"
        )
    except Exception as e:
        logger.error(f"Failed to initialize GCS uploader: {e}")
        sys.exit(1)
    
    # Initialize video processor (will be reused)
    video_processor = VideoProcessor(base_output_dir, logger=logger)
    
    # Process Switzerland manifest
    switzerland_output_dir = os.path.join(base_output_dir, "switzerland")
    switzerland_manifest_path = os.path.join(
        switzerland_output_dir,
        "manifests",
        "video_manifest_switzerland.json"
    )
    
    logger.info("=" * 60)
    logger.info("Processing Switzerland manifest")
    logger.info("=" * 60)
    switzerland_stats = process_country_manifest(
        switzerland_manifest_path,
        switzerland_output_dir,
        "Switzerland",
        gcs_uploader_switzerland,
        video_processor,
        logger,
        proxy,
        download_delay
    )
    
    # Process Italy manifest
    italy_output_dir = os.path.join(base_output_dir, "italy")
    italy_manifest_path = os.path.join(
        italy_output_dir,
        "manifests",
        "video_manifest_italy.json"
    )
    
    logger.info("=" * 60)
    logger.info("Processing Italy manifest")
    logger.info("=" * 60)
    italy_stats = process_country_manifest(
        italy_manifest_path,
        italy_output_dir,
        "Italy",
        gcs_uploader_italy,
        video_processor,
        logger,
        proxy,
        download_delay
    )
    
    # Print summary
    logger.info("=" * 60)
    logger.info("Migration Summary")
    logger.info("=" * 60)
    logger.info(f"Switzerland:")
    logger.info(f"  Total videos: {switzerland_stats['total']}")
    logger.info(f"  Uploaded: {switzerland_stats['uploaded']}")
    logger.info(f"  Skipped (already uploaded): {switzerland_stats['skipped']}")
    logger.info(f"  Failed: {switzerland_stats['failed']}")
    logger.info(f"  Download failed: {switzerland_stats['download_failed']}")
    logger.info("")
    logger.info(f"Italy:")
    logger.info(f"  Total videos: {italy_stats['total']}")
    logger.info(f"  Uploaded: {italy_stats['uploaded']}")
    logger.info(f"  Skipped (already uploaded): {italy_stats['skipped']}")
    logger.info(f"  Failed: {italy_stats['failed']}")
    logger.info(f"  Download failed: {italy_stats['download_failed']}")
    logger.info("")
    logger.info(f"Total uploaded: {switzerland_stats['uploaded'] + italy_stats['uploaded']}")
    logger.info("Migration completed!")


if __name__ == "__main__":
    main()

