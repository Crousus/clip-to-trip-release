"""
Progress manager for tracking download progress and enabling resume functionality
"""

import json
import os
import logging
from datetime import datetime
from typing import Dict, List, Optional


class ProgressManager:
    """Manages download progress and enables resume functionality"""
    
    def __init__(self, progress_file: str, logger: Optional[logging.Logger] = None):
        self.progress_file = progress_file
        self.logger = logger or logging.getLogger(__name__)
        self.progress_data = self._load_progress()
        
    def _load_progress(self) -> Dict:
        """Load progress from file"""
        if os.path.exists(self.progress_file):
            try:
                with open(self.progress_file, 'r', encoding='utf-8') as f:
                    progress = json.load(f)
                    self.logger.info(f"Loaded progress from {self.progress_file}")
                    return progress
            except Exception as e:
                self.logger.error(f"Error loading progress file: {e}")
                return self._create_empty_progress()
        else:
            return self._create_empty_progress()
    
    def _create_empty_progress(self) -> Dict:
        """Create empty progress structure"""
        return {
            'session_id': datetime.now().strftime('%Y%m%d_%H%M%S'),
            'started_at': datetime.now().isoformat(),
            'last_updated': datetime.now().isoformat(),
            'current_phase': 'hashtag_search',  # 'hashtag_search' or 'channel_discovery'
            'hashtag_progress': {
                'current_index': 0,
                'completed_hashtags': [],
                'total_hashtags': 0,
                'current_hashtag': None,
                'current_strategy': None,
                'current_page': 0,
                'videos_found': 0,
                'videos_processed': 0,
                'videos_skipped': 0
            },
            'channel_progress': {
                'current_index': 0,
                'completed_channels': [],
                'total_channels': 0,
                'current_channel': None,
                'videos_found': 0,
                'videos_processed': 0,
                'videos_skipped': 0
            },
            'total_stats': {
                'total_videos_found': 0,
                'total_videos_processed': 0,
                'total_videos_skipped': 0,
                'total_videos_failed': 0
            }
        }
    
    def save_progress(self):
        """Save current progress to file"""
        try:
            self.progress_data['last_updated'] = datetime.now().isoformat()
            
            # Ensure directory exists
            os.makedirs(os.path.dirname(self.progress_file), exist_ok=True)
            
            with open(self.progress_file, 'w', encoding='utf-8') as f:
                json.dump(self.progress_data, f, indent=2, ensure_ascii=False)
                
            self.logger.debug(f"Progress saved to {self.progress_file}")
            
        except Exception as e:
            self.logger.error(f"Error saving progress: {e}")
    
    def start_hashtag_phase(self, total_hashtags: int):
        """Initialize hashtag search phase"""
        self.progress_data['current_phase'] = 'hashtag_search'
        self.progress_data['hashtag_progress']['total_hashtags'] = total_hashtags
        self.progress_data['hashtag_progress']['current_index'] = 0
        self.progress_data['hashtag_progress']['completed_hashtags'] = []
        self.save_progress()
        self.logger.info(f"Started hashtag search phase with {total_hashtags} hashtags")
    
    def start_channel_phase(self, total_channels: int):
        """Initialize channel discovery phase"""
        self.progress_data['current_phase'] = 'channel_discovery'
        self.progress_data['channel_progress']['total_channels'] = total_channels
        self.progress_data['channel_progress']['current_index'] = 0
        self.progress_data['channel_progress']['completed_channels'] = []
        self.save_progress()
        self.logger.info(f"Started channel discovery phase with {total_channels} channels")
    
    def update_hashtag_progress(self, hashtag: str, strategy: str = None, page: int = 0, 
                               videos_found: int = 0, videos_processed: int = 0, videos_skipped: int = 0,
                               total_pages_searched: int = 0):
        """Update hashtag search progress"""
        self.progress_data['hashtag_progress']['current_hashtag'] = hashtag
        self.progress_data['hashtag_progress']['current_strategy'] = strategy
        self.progress_data['hashtag_progress']['current_page'] = page
        self.progress_data['hashtag_progress']['total_pages_searched'] = total_pages_searched
        self.progress_data['hashtag_progress']['videos_found'] += videos_found
        self.progress_data['hashtag_progress']['videos_processed'] += videos_processed
        self.progress_data['hashtag_progress']['videos_skipped'] += videos_skipped
        
        # Update total stats
        self.progress_data['total_stats']['total_videos_found'] += videos_found
        self.progress_data['total_stats']['total_videos_processed'] += videos_processed
        self.progress_data['total_stats']['total_videos_skipped'] += videos_skipped
        
        self.save_progress()
    
    def complete_hashtag(self, hashtag: str):
        """Mark hashtag as completed"""
        if hashtag not in self.progress_data['hashtag_progress']['completed_hashtags']:
            self.progress_data['hashtag_progress']['completed_hashtags'].append(hashtag)
            self.progress_data['hashtag_progress']['current_index'] += 1
            self.save_progress()
            self.logger.info(f"Completed hashtag: {hashtag}")
    
    def update_channel_progress(self, channel_id: str, videos_found: int = 0, 
                               videos_processed: int = 0, videos_skipped: int = 0):
        """Update channel discovery progress"""
        self.progress_data['channel_progress']['current_channel'] = channel_id
        self.progress_data['channel_progress']['videos_found'] += videos_found
        self.progress_data['channel_progress']['videos_processed'] += videos_processed
        self.progress_data['channel_progress']['videos_skipped'] += videos_skipped
        
        # Update total stats
        self.progress_data['total_stats']['total_videos_found'] += videos_found
        self.progress_data['total_stats']['total_videos_processed'] += videos_processed
        self.progress_data['total_stats']['total_videos_skipped'] += videos_skipped
        
        self.save_progress()
    
    def complete_channel(self, channel_id: str):
        """Mark channel as completed"""
        if channel_id not in self.progress_data['channel_progress']['completed_channels']:
            self.progress_data['channel_progress']['completed_channels'].append(channel_id)
            self.progress_data['channel_progress']['current_index'] += 1
            self.save_progress()
            self.logger.info(f"Completed channel: {channel_id}")
    
    def get_resume_info(self) -> Dict:
        """Get information needed to resume from current position"""
        return {
            'can_resume': self.progress_data['current_phase'] is not None,
            'current_phase': self.progress_data['current_phase'],
            'hashtag_index': self.progress_data['hashtag_progress']['current_index'],
            'channel_index': self.progress_data['channel_progress']['current_index'],
            'completed_hashtags': self.progress_data['hashtag_progress']['completed_hashtags'],
            'completed_channels': self.progress_data['channel_progress']['completed_channels'],
            'total_stats': self.progress_data['total_stats']
        }
    
    def is_hashtag_completed(self, hashtag: str) -> bool:
        """Check if hashtag has been completed"""
        return hashtag in self.progress_data['hashtag_progress']['completed_hashtags']
    
    def is_channel_completed(self, channel_id: str) -> bool:
        """Check if channel has been completed"""
        return channel_id in self.progress_data['channel_progress']['completed_channels']
    
    def get_progress_summary(self) -> str:
        """Get a summary of current progress"""
        hashtag_progress = self.progress_data['hashtag_progress']
        channel_progress = self.progress_data['channel_progress']
        total_stats = self.progress_data['total_stats']
        
        summary = f"""
=== DOWNLOAD PROGRESS SUMMARY ===
Session ID: {self.progress_data['session_id']}
Started: {self.progress_data['started_at']}
Last Updated: {self.progress_data['last_updated']}
Current Phase: {self.progress_data['current_phase']}

HASHTAG SEARCH:
- Progress: {hashtag_progress['current_index']}/{hashtag_progress['total_hashtags']} hashtags
- Completed: {len(hashtag_progress['completed_hashtags'])} hashtags
- Current: {hashtag_progress['current_hashtag'] or 'None'}
- Current Strategy: {hashtag_progress['current_strategy'] or 'None'}
- Current Page: {hashtag_progress['current_page']}
- Total Pages Searched: {hashtag_progress.get('total_pages_searched', 0)}
- Videos Found: {hashtag_progress['videos_found']}
- Videos Processed: {hashtag_progress['videos_processed']}
- Videos Skipped: {hashtag_progress['videos_skipped']}

CHANNEL DISCOVERY:
- Progress: {channel_progress['current_index']}/{channel_progress['total_channels']} channels
- Completed: {len(channel_progress['completed_channels'])} channels
- Current: {channel_progress['current_channel'] or 'None'}
- Videos Found: {channel_progress['videos_found']}
- Videos Processed: {channel_progress['videos_processed']}
- Videos Skipped: {channel_progress['videos_skipped']}

TOTAL STATISTICS:
- Total Videos Found: {total_stats['total_videos_found']}
- Total Videos Processed: {total_stats['total_videos_processed']}
- Total Videos Skipped: {total_stats['total_videos_skipped']}
- Total Videos Failed: {total_stats['total_videos_failed']}
================================
        """
        return summary.strip()
    
    def clear_progress(self):
        """Clear progress file (useful for starting fresh)"""
        try:
            if os.path.exists(self.progress_file):
                os.remove(self.progress_file)
                self.logger.info(f"Cleared progress file: {self.progress_file}")
            self.progress_data = self._create_empty_progress()
        except Exception as e:
            self.logger.error(f"Error clearing progress: {e}")
