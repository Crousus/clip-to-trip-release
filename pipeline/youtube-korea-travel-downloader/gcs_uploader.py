"""
Google Cloud Storage Uploader for YouTube Korea Travel Downloader
Handles uploading processed videos to Google Cloud Storage
"""

import os
import logging
from typing import Dict, Optional
from datetime import datetime

from google.cloud import storage
from google.cloud.exceptions import NotFound, GoogleCloudError


class GCSUploader:
    """Handles uploading processed videos to Google Cloud Storage"""
    
    def __init__(self, bucket_name: str, credentials_path: Optional[str] = None, logger: Optional[logging.Logger] = None, make_public: bool = True, country_name: Optional[str] = None):
        """
        Initialize GCS uploader
        
        Args:
            bucket_name: Name of the GCS bucket
            credentials_path: Path to service account JSON file (optional)
            logger: Logger instance (optional)
            make_public: Whether to make uploaded objects publicly accessible
            country_name: Optional country name to organize videos in country-specific folders
        """
        self.bucket_name = bucket_name
        self.logger = logger or logging.getLogger(__name__)
        self.make_public = make_public
        self.country_name = country_name.lower() if country_name else None
        
        try:
            # Initialize GCS client
            if credentials_path and os.path.exists(credentials_path):
                self.client = storage.Client.from_service_account_json(credentials_path)
                self.logger.info(f"GCS client initialized with service account: {credentials_path}")
            else:
                # Use default credentials (environment variable or metadata server)
                self.client = storage.Client()
                self.logger.info("GCS client initialized with default credentials")
            
            # Get bucket reference
            self.bucket = self.client.bucket(bucket_name)
            
            # Test bucket access
            if not self.bucket.exists():
                raise ValueError(f"Bucket '{bucket_name}' does not exist or is not accessible")
                
            self.logger.info(f"Connected to GCS bucket: {bucket_name}")
            
        except Exception as e:
            self.logger.error(f"Error initializing GCS client: {e}")
            raise
    
    def upload_video(self, local_file_path: str, video_id: str, metadata: Dict = None) -> Dict:
        """
        Upload processed video to GCS
        
        Args:
            local_file_path: Path to the local processed video file
            video_id: YouTube video ID
            metadata: Additional metadata to store with the file
            
        Returns:
            Dict with upload results
        """
        if not os.path.exists(local_file_path):
            return {
                'success': False,
                'error': f'Local file not found: {local_file_path}',
                'gcs_path': None
            }
        
        try:
            # Generate GCS object name with country folder if provided
            file_extension = os.path.splitext(local_file_path)[1]
            if self.country_name:
                gcs_object_name = f"processed_videos_new/{self.country_name}/{video_id}{file_extension}"
            else:
                gcs_object_name = f"processed_videos_new/{video_id}{file_extension}"
            
            # Create blob
            blob = self.bucket.blob(gcs_object_name)
            
            # Set metadata
            blob_metadata = {
                'video_id': video_id,
                'uploaded_at': datetime.now().isoformat(),
                'content_type': 'video/mp4',
                'processed': 'true',
                'resolution': '720p',
                'fps': '10'
            }
            
            # Add custom metadata if provided
            if metadata:
                blob_metadata.update(metadata)
            
            blob.metadata = blob_metadata
            
            # Upload file
            self.logger.info(f"Uploading {video_id} to GCS...")
            blob.upload_from_filename(local_file_path)
            
            # Make blob publicly readable (optional)
            public_url = None
            if self.make_public:
                try:
                    blob.make_public()
                    public_url = blob.public_url
                    self.logger.info(f"Made video {video_id} publicly accessible")
                except Exception as e:
                    self.logger.warning(f"Could not make video {video_id} public: {e}")
                    self.logger.info("Video uploaded successfully but not publicly accessible")
                    # Still return success, just without public URL
            
            self.logger.info(f"Successfully uploaded {video_id} to GCS: {public_url}")
            
            return {
                'success': True,
                'gcs_path': f"gs://{self.bucket_name}/{gcs_object_name}",
                'public_url': public_url,
                'object_name': gcs_object_name,
                'file_size': os.path.getsize(local_file_path),
                'uploaded_at': datetime.now().isoformat()
            }
            
        except GoogleCloudError as e:
            error_msg = f"GCS upload error: {str(e)}"
            self.logger.error(f"Error uploading {video_id}: {error_msg}")
            return {
                'success': False,
                'error': error_msg,
                'gcs_path': None
            }
            
        except Exception as e:
            error_msg = f"Unexpected error uploading {video_id}: {str(e)}"
            self.logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg,
                'gcs_path': None
            }
    
    def upload_original_video(self, local_file_path: str, video_id: str, metadata: Dict = None) -> Dict:
        """
        Upload original (unprocessed) video to GCS
        
        Args:
            local_file_path: Path to the local original video file
            video_id: YouTube video ID
            metadata: Additional metadata to store with the file (should include original resolution info)
            
        Returns:
            Dict with upload results
        """
        if not os.path.exists(local_file_path):
            return {
                'success': False,
                'error': f'Local file not found: {local_file_path}',
                'gcs_path': None
            }
        
        try:
            # Generate GCS object name with country folder if provided
            file_extension = os.path.splitext(local_file_path)[1]
            if self.country_name:
                gcs_object_name = f"video_original/{self.country_name}/{video_id}{file_extension}"
            else:
                gcs_object_name = f"video_original/{video_id}{file_extension}"
            
            # Create blob
            blob = self.bucket.blob(gcs_object_name)
            
            # Determine content type based on file extension
            content_type_map = {
                '.mp4': 'video/mp4',
                '.webm': 'video/webm',
                '.mkv': 'video/x-matroska',
                '.avi': 'video/x-msvideo',
                '.mov': 'video/quicktime'
            }
            content_type = content_type_map.get(file_extension.lower(), 'video/mp4')
            
            # Set metadata
            blob_metadata = {
                'video_id': video_id,
                'uploaded_at': datetime.now().isoformat(),
                'content_type': content_type,
                'processed': 'false'
            }
            
            # Add custom metadata if provided
            if metadata:
                blob_metadata.update(metadata)
            
            blob.metadata = blob_metadata
            
            # Upload file
            self.logger.info(f"Uploading original video {video_id} to GCS...")
            blob.upload_from_filename(local_file_path, content_type=content_type)
            
            # Make blob publicly readable (optional)
            public_url = None
            if self.make_public:
                try:
                    blob.make_public()
                    public_url = blob.public_url
                    self.logger.info(f"Made original video {video_id} publicly accessible")
                except Exception as e:
                    self.logger.warning(f"Could not make original video {video_id} public: {e}")
                    self.logger.info("Original video uploaded successfully but not publicly accessible")
                    # Still return success, just without public URL
            
            self.logger.info(f"Successfully uploaded original video {video_id} to GCS: {public_url}")
            
            return {
                'success': True,
                'gcs_path': f"gs://{self.bucket_name}/{gcs_object_name}",
                'public_url': public_url,
                'object_name': gcs_object_name,
                'file_size': os.path.getsize(local_file_path),
                'uploaded_at': datetime.now().isoformat()
            }
            
        except GoogleCloudError as e:
            error_msg = f"GCS upload error: {str(e)}"
            self.logger.error(f"Error uploading original video {video_id}: {error_msg}")
            return {
                'success': False,
                'error': error_msg,
                'gcs_path': None
            }
            
        except Exception as e:
            error_msg = f"Unexpected error uploading original video {video_id}: {str(e)}"
            self.logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg,
                'gcs_path': None
            }
    
    def upload_thumbnail(self, local_file_path: str, video_id: str, metadata: Dict = None) -> Dict:
        """
        Upload thumbnail image to GCS under thumbnails directory
        
        Args:
            local_file_path: Path to the local thumbnail file
            video_id: YouTube video ID (used as filename)
            metadata: Additional metadata to store with the file
            
        Returns:
            Dict with upload results
        """
        if not os.path.exists(local_file_path):
            return {
                'success': False,
                'error': f'Local file not found: {local_file_path}',
                'gcs_path': None
            }
        
        try:
            # Get file extension from local file
            file_extension = os.path.splitext(local_file_path)[1]
            
            # Generate GCS object name with country folder if provided
            # Save under thumbnails directory with same filename as video
            if self.country_name:
                gcs_object_name = f"thumbnails/{self.country_name}/{video_id}{file_extension}"
            else:
                gcs_object_name = f"thumbnails/{video_id}{file_extension}"
            
            # Create blob
            blob = self.bucket.blob(gcs_object_name)
            
            # Determine content type based on file extension
            content_type_map = {
                '.jpg': 'image/jpeg',
                '.jpeg': 'image/jpeg',
                '.png': 'image/png',
                '.webp': 'image/webp',
                '.gif': 'image/gif'
            }
            content_type = content_type_map.get(file_extension.lower(), 'image/jpeg')
            
            # Set metadata
            blob_metadata = {
                'video_id': video_id,
                'uploaded_at': datetime.now().isoformat(),
                'content_type': content_type,
                'thumbnail': 'true'
            }
            
            # Add custom metadata if provided
            if metadata:
                blob_metadata.update(metadata)
            
            blob.metadata = blob_metadata
            
            # Upload file
            self.logger.info(f"Uploading thumbnail {video_id} to GCS...")
            blob.upload_from_filename(local_file_path, content_type=content_type)
            
            # Make blob publicly readable (optional)
            public_url = None
            if self.make_public:
                try:
                    blob.make_public()
                    public_url = blob.public_url
                    self.logger.info(f"Made thumbnail {video_id} publicly accessible")
                except Exception as e:
                    self.logger.warning(f"Could not make thumbnail {video_id} public: {e}")
                    self.logger.info("Thumbnail uploaded successfully but not publicly accessible")
                    # Still return success, just without public URL
            
            self.logger.info(f"Successfully uploaded thumbnail {video_id} to GCS: {public_url}")
            
            return {
                'success': True,
                'gcs_path': f"gs://{self.bucket_name}/{gcs_object_name}",
                'public_url': public_url,
                'object_name': gcs_object_name,
                'file_size': os.path.getsize(local_file_path),
                'uploaded_at': datetime.now().isoformat()
            }
            
        except GoogleCloudError as e:
            error_msg = f"GCS upload error: {str(e)}"
            self.logger.error(f"Error uploading thumbnail {video_id}: {error_msg}")
            return {
                'success': False,
                'error': error_msg,
                'gcs_path': None
            }
            
        except Exception as e:
            error_msg = f"Unexpected error uploading thumbnail {video_id}: {str(e)}"
            self.logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg,
                'gcs_path': None
            }
    
    def delete_video(self, video_id: str) -> bool:
        """
        Delete video from GCS
        
        Args:
            video_id: YouTube video ID
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Find the blob by video_id in metadata
            if self.country_name:
                prefix = f"processed_videos_new/{self.country_name}/"
            else:
                prefix = "processed_videos_new/"
            blobs = self.bucket.list_blobs(prefix=prefix)
            
            for blob in blobs:
                if blob.metadata and blob.metadata.get('video_id') == video_id:
                    blob.delete()
                    self.logger.info(f"Deleted video {video_id} from GCS")
                    return True
            
            self.logger.warning(f"Video {video_id} not found in GCS")
            return False
            
        except Exception as e:
            self.logger.error(f"Error deleting video {video_id} from GCS: {e}")
            return False
    
    def list_videos(self, limit: int = 100) -> list:
        """
        List uploaded videos
        
        Args:
            limit: Maximum number of videos to return
            
        Returns:
            List of video metadata
        """
        try:
            videos = []
            if self.country_name:
                prefix = f"processed_videos_new/{self.country_name}/"
            else:
                prefix = "processed_videos_new/"
            blobs = self.bucket.list_blobs(prefix=prefix, max_results=limit)
            
            for blob in blobs:
                if blob.metadata:
                    video_info = {
                        'video_id': blob.metadata.get('video_id'),
                        'gcs_path': f"gs://{self.bucket_name}/{blob.name}",
                        'public_url': blob.public_url,
                        'file_size': blob.size,
                        'uploaded_at': blob.metadata.get('uploaded_at'),
                        'created': blob.time_created.isoformat() if blob.time_created else None
                    }
                    videos.append(video_info)
            
            return videos
            
        except Exception as e:
            self.logger.error(f"Error listing videos from GCS: {e}")
            return []
    
    def list_original_videos(self) -> set:
        """
        List all original videos in the video_original folder and return their video IDs
        
        Returns:
            Set of video IDs that are already uploaded as original videos
        """
        try:
            video_ids = set()
            if self.country_name:
                prefix = f"video_original/{self.country_name}/"
            else:
                prefix = "video_original/"
            
            self.logger.info(f"Listing original videos from GCS bucket with prefix: {prefix}")
            blobs = self.bucket.list_blobs(prefix=prefix)
            
            for blob in blobs:
                # Extract video_id from blob name or metadata
                if blob.metadata and blob.metadata.get('video_id'):
                    video_id = blob.metadata.get('video_id')
                    video_ids.add(video_id)
                else:
                    # Fallback: extract from filename (e.g., video_original/switzerland/VIDEO_ID.mp4)
                    filename = os.path.basename(blob.name)
                    video_id = os.path.splitext(filename)[0]
                    if video_id:
                        video_ids.add(video_id)
            
            self.logger.info(f"Found {len(video_ids)} original videos already in GCS bucket")
            return video_ids
            
        except Exception as e:
            self.logger.error(f"Error listing original videos from GCS: {e}")
            return set()
    
    def get_video_url(self, video_id: str) -> Optional[str]:
        """
        Get public URL for a video
        
        Args:
            video_id: YouTube video ID
            
        Returns:
            Public URL if found and accessible, None otherwise
        """
        try:
            if self.country_name:
                prefix = f"processed_videos_new/{self.country_name}/"
            else:
                prefix = "processed_videos_new/"
            blobs = self.bucket.list_blobs(prefix=prefix)
            
            for blob in blobs:
                if blob.metadata and blob.metadata.get('video_id') == video_id:
                    try:
                        return blob.public_url
                    except Exception:
                        # If public_url is not accessible, return the GCS path
                        return f"gs://{self.bucket_name}/{blob.name}"
            
            return None
            
        except Exception as e:
            self.logger.error(f"Error getting URL for video {video_id}: {e}")
            return None
