"""
Manifest manager for storing video metadata
"""

import json
import os
from datetime import datetime
from typing import Dict, List


class ManifestManager:
    """Manages video metadata manifests"""
    
    def __init__(self, output_dir: str, country_name: str = None):
        """
        Initialize manifest manager
        
        Args:
            output_dir: Directory where manifest will be stored
            country_name: Optional country name to include in manifest filename
        """
        self.output_dir = output_dir
        self.country_name = country_name
        
        # Generate manifest filename with country name if provided
        if country_name:
            manifest_filename = f"video_manifest_{country_name.lower()}.json"
        else:
            manifest_filename = "video_manifest.json"
        
        self.manifest_file = os.path.join(output_dir, "manifests", manifest_filename)
        self.videos = self._load_manifest()
        
    def _load_manifest(self) -> List[Dict]:
        """Load existing manifest or create new one"""
        if os.path.exists(self.manifest_file):
            try:
                with open(self.manifest_file, 'r', encoding='utf-8') as f:
                    return json.load(f)
            except Exception as e:
                print(f"Error loading manifest: {e}")
                return []
        return []
        
    def add_video(self, video_info: Dict):
        """Add video information to manifest"""
        # Add timestamp
        video_info['added_to_manifest'] = datetime.now().isoformat()
        
        # Check if video already exists
        video_id = video_info.get('video_id', '')
        existing_index = None
        
        for i, existing_video in enumerate(self.videos):
            if existing_video.get('video_id') == video_id:
                existing_index = i
                break
                
        if existing_index is not None:
            # Update existing video
            self.videos[existing_index] = video_info
        else:
            # Add new video
            self.videos.append(video_info)
            
        self._save_manifest()
        
    def _save_manifest(self):
        """Save manifest to file"""
        try:
            # Ensure manifests directory exists
            os.makedirs(os.path.dirname(self.manifest_file), exist_ok=True)
            
            with open(self.manifest_file, 'w', encoding='utf-8') as f:
                json.dump(self.videos, f, indent=2, ensure_ascii=False)
        except Exception as e:
            print(f"Error saving manifest: {e}")
            
    def get_video_count(self) -> int:
        """Get total number of videos in manifest"""
        return len(self.videos)
        
    def get_videos_by_hashtag(self, hashtag: str) -> List[Dict]:
        """Get all videos for a specific hashtag"""
        return [video for video in self.videos if video.get('hashtag') == hashtag]
        
    def get_successful_downloads(self) -> List[Dict]:
        """Get all successfully downloaded videos"""
        return [video for video in self.videos if video.get('download_status') == 'success']
        
    def video_exists(self, video_id: str) -> bool:
        """Check if a video with the given ID already exists in the manifest"""
        return any(video.get('video_id') == video_id for video in self.videos)
        
    def get_video_by_id(self, video_id: str) -> Dict:
        """Get video information by video ID"""
        for video in self.videos:
            if video.get('video_id') == video_id:
                return video
        return {}
        
    def export_to_csv(self, filename: str = None):
        """Export manifest to CSV format"""
        if not filename:
            # Generate CSV filename with country name if provided
            if self.country_name:
                csv_filename = f"video_manifest_{self.country_name.lower()}.csv"
            else:
                csv_filename = "video_manifest.csv"
            filename = os.path.join(self.output_dir, "manifests", csv_filename)
            
        import csv
        
        if not self.videos:
            return
            
        fieldnames = [
            'video_id', 'title', 'uploader_name', 'upload_date', 
            'hashtag', 'views', 'duration', 'download_status', 
            'added_to_manifest', 'url'
        ]
        
        with open(filename, 'w', newline='', encoding='utf-8') as csvfile:
            writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
            writer.writeheader()
            
            for video in self.videos:
                row = {field: video.get(field, '') for field in fieldnames}
                writer.writerow(row)
                
        print(f"Manifest exported to: {filename}")
