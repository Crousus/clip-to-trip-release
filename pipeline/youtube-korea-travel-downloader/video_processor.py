"""
Video Processor for YouTube Korea Travel Downloader
Processes downloaded videos using ffmpeg to convert to 720p and 10fps
"""

import os
import logging
import subprocess
from typing import Dict, Optional
from datetime import datetime

import ffmpeg


class VideoProcessor:
    """Handles video processing using ffmpeg"""
    
    def __init__(self, output_dir: str, logger: Optional[logging.Logger] = None):
        self.output_dir = output_dir
        self.logger = logger or logging.getLogger(__name__)
        self.processed_dir = os.path.join(output_dir, 'processed')
        
        # Create processed directory if it doesn't exist
        os.makedirs(self.processed_dir, exist_ok=True)
        
    def check_ffmpeg_available(self) -> bool:
        """Check if ffmpeg is available on the system"""
        try:
            subprocess.run(['ffmpeg', '-version'], 
                         capture_output=True, 
                         check=True)
            return True
        except (subprocess.CalledProcessError, FileNotFoundError):
            self.logger.error("ffmpeg is not available on the system")
            return False
    
    def get_video_info(self, video_path: str) -> Dict:
        """Get video information using ffprobe"""
        try:
            probe = ffmpeg.probe(video_path)
            video_stream = next((stream for stream in probe['streams'] 
                               if stream['codec_type'] == 'video'), None)
            
            if video_stream:
                return {
                    'width': int(video_stream.get('width', 0)),
                    'height': int(video_stream.get('height', 0)),
                    'fps': eval(video_stream.get('r_frame_rate', '0/1')),
                    'duration': float(probe.get('format', {}).get('duration', 0)),
                    'size': int(probe.get('format', {}).get('size', 0))
                }
        except Exception as e:
            self.logger.warning(f"Error getting video info for {video_path}: {e}")
            
        return {
            'width': 0,
            'height': 0,
            'fps': 0,
            'duration': 0,
            'size': 0
        }
    
    def process_video(self, video_path: str, video_id: str, delete_original: bool = True) -> Dict:
        """
        Process video to 720p and 10fps
        
        Args:
            video_path: Path to the original video file
            video_id: YouTube video ID
            delete_original: Whether to delete the original file after processing
            
        Returns:
            Dict with processing results
        """
        if not os.path.exists(video_path):
            return {
                'success': False,
                'error': f'Video file not found: {video_path}',
                'processed_path': None
            }
        
        if not self.check_ffmpeg_available():
            return {
                'success': False,
                'error': 'ffmpeg is not available on the system',
                'processed_path': None
            }
        
        try:
            # Get original video info
            original_info = self.get_video_info(video_path)
            self.logger.info(f"Original video info: {original_info}")
            
            # Define output path
            processed_filename = f"{video_id}_processed.mp4"
            processed_path = os.path.join(self.processed_dir, processed_filename)
            
            # Remove existing processed file if it exists
            if os.path.exists(processed_path):
                os.remove(processed_path)
            
            # Configure ffmpeg processing
            # Target: 720p resolution and 10fps
            input_stream = ffmpeg.input(video_path)
            
            # Process video stream - ensure dimensions are divisible by 2
            video_stream = input_stream.video.filter(
                'scale', 
                width=1280, 
                height=720, 
                force_original_aspect_ratio='decrease'
            ).filter(
                'scale',
                width='iw-mod(iw,2)',  # Ensure width is divisible by 2
                height='ih-mod(ih,2)'  # Ensure height is divisible by 2
            ).filter(
                'fps', 
                fps=10
            )
            
            # Process audio stream (if exists)
            audio_stream = input_stream.audio
            
            # Output configuration
            output_stream = ffmpeg.output(
                video_stream, 
                audio_stream, 
                processed_path,
                vcodec='libx264',
                acodec='aac',
                preset='medium',
                crf=23
            )
            
            # Run ffmpeg
            self.logger.info(f"Processing video {video_id} to 720p/10fps...")
            ffmpeg.run(output_stream, overwrite_output=True, quiet=True)
            
            # Get processed video info
            processed_info = self.get_video_info(processed_path)
            self.logger.info(f"Processed video info: {processed_info}")
            
            # Calculate compression ratio
            compression_ratio = 0
            if original_info['size'] > 0:
                compression_ratio = (1 - processed_info['size'] / original_info['size']) * 100
            
            # Delete original file if requested and processing was successful
            original_deleted = False
            if delete_original:
                original_deleted = self.cleanup_original(video_path)
                if original_deleted:
                    self.logger.info(f"Deleted original video: {video_path}")
                else:
                    self.logger.warning(f"Failed to delete original video: {video_path}")
            
            return {
                'success': True,
                'processed_path': processed_path,
                'original_info': original_info,
                'processed_info': processed_info,
                'compression_ratio': compression_ratio,
                'original_deleted': original_deleted,
                'processed_at': datetime.now().isoformat()
            }
            
        except ffmpeg.Error as e:
            error_msg = f"ffmpeg error: {e.stderr.decode() if e.stderr else str(e)}"
            self.logger.error(f"Error processing video {video_id}: {error_msg}")
            return {
                'success': False,
                'error': error_msg,
                'processed_path': None
            }
            
        except Exception as e:
            error_msg = f"Unexpected error processing video {video_id}: {str(e)}"
            self.logger.error(error_msg)
            return {
                'success': False,
                'error': error_msg,
                'processed_path': None
            }
    
    def cleanup_original(self, video_path: str) -> bool:
        """
        Remove original video file after successful processing
        
        Args:
            video_path: Path to the original video file
            
        Returns:
            True if cleanup was successful, False otherwise
        """
        try:
            if os.path.exists(video_path):
                os.remove(video_path)
                self.logger.info(f"Cleaned up original video: {video_path}")
                return True
        except Exception as e:
            self.logger.error(f"Error cleaning up original video {video_path}: {e}")
            
        return False
