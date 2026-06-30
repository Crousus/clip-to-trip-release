"""
Universal YouTube Travel Video Downloader
Downloads YouTube Shorts/Reels related to travel using hashtags
Uses YouTube Data API for searching
"""

import glob
import json
import logging
import os
import pickle
import queue
import threading
import time
import requests
from dataclasses import dataclass
from datetime import datetime
from typing import List, Dict, Optional

import yt_dlp
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow

# Add the project root to the system path
import sys
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import common.config_loader # This will load the config.env file
from manifest_manager import ManifestManager
from video_processor import VideoProcessor
from gcs_uploader import GCSUploader
from progress_manager import ProgressManager


@dataclass
class CountryConfig:
    """Configuration for country-specific download settings"""
    country_name: str
    hashtags: List[str]
    travel_channels: List[str]
    channel_filter_keywords: Optional[List[str]] = None
    output_dir: Optional[str] = None


class YouTubeTravelDownloader:
    """Generic class for downloading travel videos from YouTube using Data API"""

    def __init__(self, country_config: CountryConfig, cancel_event: Optional[threading.Event] = None):
        """
        Initialize the downloader with country-specific configuration

        Args:
            country_config: CountryConfig object containing country-specific settings
            cancel_event: admin: optional threading.Event set externally to
                request a cooperative stop mid-search or mid-download. When
                set, search/download loops return their partial results
                rather than raising, so callers always get a normal return.
        """
        self.country_config = country_config
        # admin: cancel-awareness — checked by round-robin search and the
        # pipelined download loop to support `ctt pipeline cancel`.
        self.cancel_event = cancel_event
        # Initialize logger first (basic setup)
        self.logger = logging.getLogger(__name__)
        self._load_config_from_env()  # This sets self.output_dir based on country_config
        # Setup full logging configuration now that output_dir is set
        self.setup_logging()
        self.manifest_manager = ManifestManager(self.output_dir, country_name=country_config.country_name)
        self.video_processor = VideoProcessor(self.output_dir)
        self.progress_manager = ProgressManager(self.progress_file, logger=self.logger) if self.enable_resume else None
        self.gcs_uploader = None
        self.youtube_service = None
        # Guards ManifestManager.add_video when the download loop is pipelined
        # (fetcher thread may mark failures concurrently with the main thread's
        # per-video process+upload). Plain add_video mutates a dict + writes JSON
        # so concurrent callers would race without this lock.
        self._manifest_lock = threading.Lock()
        
        # Initialize GCS uploader if enabled
        if self.enable_gcs_upload:
            try:
                self.gcs_uploader = GCSUploader(
                    bucket_name=self.gcs_bucket_name,
                    credentials_path=self.gcs_credentials_path,
                    logger=self.logger,
                    make_public=self.gcs_public_access,
                    country_name=country_config.country_name
                )
            except Exception as e:
                self.logger.error(f"Failed to initialize GCS uploader: {e}")
                self.logger.warning("Continuing without GCS upload functionality")
                self.gcs_uploader = None
            
    def _is_cancelled(self) -> bool:
        """admin: return True if an external cancel has been requested."""
        return self.cancel_event is not None and self.cancel_event.is_set()

    def _load_config_from_env(self):
        """Load all configuration from environment variables."""
        base_output_dir = os.getenv("OUTPUT_DIR", os.path.join(os.getcwd(), "downloads"))
        # If country config has output_dir, use it; otherwise use base + country name
        if not self.country_config.output_dir:
            self.output_dir = os.path.join(base_output_dir, self.country_config.country_name.lower())
        else:
            self.output_dir = self.country_config.output_dir
            
        self.enable_resume = os.getenv("ENABLE_RESUME", "true").lower() == "true"
        self.progress_file = os.path.join(self.output_dir, "progress.json")
        self.enable_gcs_upload = os.getenv("ENABLE_GCS_UPLOAD", "true").lower() == "true"
        self.gcs_bucket_name = os.getenv("GCS_BUCKET_NAME")
        self.gcs_credentials_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS") # Use central creds
        self.gcs_public_access = os.getenv("GCS_PUBLIC_ACCESS", "true").lower() == "true"
        self.search_strategies = os.getenv("SEARCH_STRATEGIES", "relevance,date,viewCount").split(',')
        self.max_videos_per_search_term = int(os.getenv("MAX_VIDEOS_PER_SEARCH_TERM", 800))
        self.max_results_per_search = int(os.getenv("MAX_RESULTS_PER_SEARCH", 50))
        self.download_delay = int(os.getenv("DOWNLOAD_DELAY", 3))
        self.hashtag_delay = int(os.getenv("HASHTAG_DELAY", 5))
        self.skip_existing_videos = os.getenv("SKIP_EXISTING_VIDEOS", "true").lower() == "true"
        self.enable_video_processing = os.getenv("ENABLE_VIDEO_PROCESSING", "true").lower() == "true"
        self.cleanup_original = os.getenv("CLEANUP_ORIGINAL", "true").lower() == "true"
        self.proxy = os.getenv("PROXY", None)
        self.client_secrets_file = os.getenv("YOUTUBE_CLIENT_SECRET")
        self.enable_channel_discovery = os.getenv("ENABLE_CHANNEL_DISCOVERY", "true").lower() == "true"
        self.max_videos_per_channel = int(os.getenv("MAX_VIDEOS_PER_CHANNEL", 15))

    def setup_logging(self):
        """Setup logging configuration"""
        # Ensure output directory exists
        os.makedirs(self.output_dir, exist_ok=True)
        
        # Create file handler with UTF-8 encoding
        file_handler = logging.FileHandler(
            os.path.join(self.output_dir, 'downloader.log'),
            encoding='utf-8'
        )
        
        # Create console handler
        console_handler = logging.StreamHandler()
        
        # Set formatter
        formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
        file_handler.setFormatter(formatter)
        console_handler.setFormatter(formatter)
        
        # Configure logger
        self.logger = logging.getLogger(__name__)
        self.logger.setLevel(logging.INFO)
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)
        
    def setup_youtube_service(self):
        """Setup YouTube Data API service using OAuth2 authentication"""
        try:
            # OAuth2 scopes
            SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]
            
            if not self.client_secrets_file or not os.path.exists(self.client_secrets_file):
                raise FileNotFoundError(f"Please set YOUTUBE_CLIENT_SECRET and ensure the file exists: {self.client_secrets_file}")
            
            creds = None
            # The file token.pickle stores the user's access and refresh tokens.
            if os.path.exists("token.pickle"):
                with open("token.pickle", "rb") as token:
                    creds = pickle.load(token)
            
            # If there are no (valid) credentials available, let the user log in.
            if not creds or not creds.valid:
                if creds and creds.expired and creds.refresh_token:
                    creds.refresh(Request())
                else:
                    flow = InstalledAppFlow.from_client_secrets_file(self.client_secrets_file, SCOPES)
                    creds = flow.run_local_server(port=0)
                # Save the credentials for the next run
                with open("token.pickle", "wb") as token:
                    pickle.dump(creds, token)
                    
            self.youtube_service = build('youtube', 'v3', credentials=creds)
            self.logger.info("YouTube Data API service initialized with OAuth2")
            
        except Exception as e:
            self.logger.error(f"Error initializing YouTube API service: {e}")
            raise
            
    def search_videos_by_query(self, query: str) -> List[Dict]:
        """Search for videos using YouTube Data API with comprehensive pagination"""
        all_videos = []
        seen_video_ids = set()
        
        try:
            # Use multiple search strategies for comprehensive results
            for strategy in self.search_strategies:
                self.logger.info(f"Searching '{query}' with strategy: {strategy}")
                
                next_page_token = None
                page_count = 0
                videos_found_for_strategy = 0
                
                # Calculate max pages needed for this strategy
                max_pages_needed = (self.max_videos_per_search_term // len(self.search_strategies)) // self.max_results_per_search
                max_pages_needed = max(max_pages_needed, 16)  # At least 16 pages (800 videos / 3 strategies / 50 per page)
                
                self.logger.info(f"Target: {max_pages_needed} pages for strategy '{strategy}' (up to {max_pages_needed * self.max_results_per_search} videos)")
                
                while page_count < max_pages_needed and len(all_videos) < self.max_videos_per_search_term:
                    try:
                        # Build search request
                        search_params = {
                            'q': query,
                            'part': 'id,snippet',
                            'maxResults': self.max_results_per_search,
                            'order': strategy,
                            'type': 'video',
                            'videoDuration': 'short',  # Focus on Shorts
                            'publishedAfter': '2022-01-01T00:00:00Z'  # Extended time range
                        }
                        
                        # Add pagination token if available
                        if next_page_token:
                            search_params['pageToken'] = next_page_token
                        
                        search_response = self.youtube_service.search().list(**search_params).execute()
                        
                        # Process search results
                        page_videos = []
                        for item in search_response.get('items', []):
                            video_id = item['id']['videoId']
                            
                            # Skip if we've already seen this video
                            if video_id in seen_video_ids:
                                continue
                            
                            seen_video_ids.add(video_id)
                            snippet = item['snippet']
                            
                            # Get additional video details
                            video_details = self.get_video_details(video_id)
                            
                            video_info = {
                                'video_id': video_id,
                                'url': f"https://www.youtube.com/watch?v={video_id}",
                                'title': snippet['title'],
                                'description': snippet['description'][:500],  # Limit description
                                'channel_title': snippet['channelTitle'],
                                'published_at': snippet['publishedAt'],
                                'thumbnail': snippet['thumbnails']['high']['url'],
                                'query': query,
                                'search_strategy': strategy,
                                'page_number': page_count + 1,
                                'found_at': datetime.now().isoformat(),
                                **video_details  # Add additional details
                            }
                            
                            page_videos.append(video_info)
                            all_videos.append(video_info)
                        
                        videos_found_for_strategy += len(page_videos)
                        page_count += 1
                        
                        self.logger.info(f"Page {page_count}: Found {len(page_videos)} new videos (total for strategy: {videos_found_for_strategy}, total overall: {len(all_videos)})")
                        
                        # Get next page token
                        next_page_token = search_response.get('nextPageToken')
                        if not next_page_token:
                            self.logger.info(f"No more pages available for strategy '{strategy}' after {page_count} pages")
                            break
                        
                        # Check if we've reached our target
                        if len(all_videos) >= self.max_videos_per_search_term:
                            self.logger.info(f"Reached target of {self.max_videos_per_search_term} videos for query '{query}'")
                            break
                        
                        # Small delay between pages to respect API limits
                        time.sleep(0.5)
                        
                    except HttpError as e:
                        self.logger.error(f"YouTube API error for query '{query}' strategy '{strategy}' page {page_count}: {e}")
                        # Check for quota exceeded error
                        if e.resp.status == 403:
                            error_details = json.loads(e.content.decode('utf-8')).get('error', {}).get('errors', [])
                            if any(err.get('reason') == 'quotaExceeded' for err in error_details):
                                self.logger.error("FATAL: YouTube API quota exceeded. The script will now terminate.")
                                self.logger.error("Please wait until the quota resets (usually at midnight PST) or request a quota increase from Google.")
                                sys.exit(1) # Exit the script
                        break
                    except Exception as e:
                        self.logger.error(f"Error searching for query '{query}' strategy '{strategy}' page {page_count}: {e}")
                        break
                
                self.logger.info(f"Strategy '{strategy}' completed: {videos_found_for_strategy} videos found in {page_count} pages")
                
                # Delay between different search strategies
                time.sleep(1)
                
                # Break if we've reached our target
                if len(all_videos) >= self.max_videos_per_search_term:
                    break
            
            self.logger.info(f"Search completed for '{query}': Found {len(all_videos)} unique videos")
            
        except Exception as e:
            self.logger.error(f"Error in comprehensive search for query '{query}': {e}")
            
        return all_videos[:self.max_videos_per_search_term]

    def search_all_queries_round_robin(self, queries: List[str]) -> Dict[str, List[Dict]]:
        """
        Breadth-first search across hashtags.

        For each strategy in self.search_strategies, rotate through every query
        one page at a time: query A page 1 → query B page 1 → … → query A page 2 → …
        This is fairer than the depth-first default (search_videos_by_query) which
        exhausts one query's whole page+strategy tree before touching the next.

        Cap semantics: self.max_videos_per_search_term is applied as a GLOBAL
        total cap across all queries in this round-robin run. Round-robin
        naturally distributes results evenly, so a global cap of N with Q queries
        gives roughly N/Q per query before the search stops.
        """
        results: Dict[str, List[Dict]] = {q: [] for q in queries}
        if not queries:
            return results

        seen_video_ids = set()
        global_cap = self.max_videos_per_search_term

        def _total_count() -> int:
            return sum(len(v) for v in results.values())

        # Per-strategy pages target, matching the depth-first version's math so
        # the total API-call budget per query is unchanged.
        max_pages_needed = (self.max_videos_per_search_term // max(len(self.search_strategies), 1)) // self.max_results_per_search
        max_pages_needed = max(max_pages_needed, 16)

        try:
            for strategy in self.search_strategies:
                if _total_count() >= global_cap:
                    break  # Already full from a previous strategy.
                self.logger.info(
                    f"=== Round-robin search | strategy='{strategy}' | queries={len(queries)} | "
                    f"target {max_pages_needed} pages/query | global cap {global_cap} ==="
                )

                # Per-query cursor state, scoped to this strategy only.
                state = {
                    q: {"next_page_token": None, "page_count": 0, "exhausted": False}
                    for q in queries
                }

                # Keep rotating until every query is exhausted for this strategy,
                # or until the global total cap is hit.
                while True:
                    # admin: cancel-awareness — stop the round-robin outer loop.
                    if self._is_cancelled():
                        self.logger.info("cancel requested — stopping round-robin search")
                        break
                    if _total_count() >= global_cap:
                        self.logger.info(
                            f"Global cap of {global_cap} videos reached, stopping search."
                        )
                        break
                    active = [
                        q for q in queries
                        if not state[q]["exhausted"]
                    ]
                    if not active:
                        break

                    for query in active:
                        # admin: cancel-awareness — bail out between queries too.
                        if self._is_cancelled():
                            self.logger.info("cancel requested — stopping round-robin search (inner)")
                            for q in queries:
                                state[q]["exhausted"] = True
                            break
                        # Re-check caps inside the inner loop — results grow as we go.
                        if state[query]["exhausted"]:
                            continue
                        if _total_count() >= global_cap:
                            # Mark remaining queries exhausted so outer `while` exits cleanly.
                            for q in queries:
                                state[q]["exhausted"] = True
                            break

                        try:
                            search_params = {
                                'q': query,
                                'part': 'id,snippet',
                                'maxResults': self.max_results_per_search,
                                'order': strategy,
                                'type': 'video',
                                'videoDuration': 'short',
                                'publishedAfter': '2022-01-01T00:00:00Z',
                            }
                            if state[query]["next_page_token"]:
                                search_params['pageToken'] = state[query]["next_page_token"]

                            search_response = self.youtube_service.search().list(**search_params).execute()

                            page_videos = []
                            for item in search_response.get('items', []):
                                video_id = item['id']['videoId']
                                if video_id in seen_video_ids:
                                    continue
                                seen_video_ids.add(video_id)
                                snippet = item['snippet']
                                video_details = self.get_video_details(video_id)
                                video_info = {
                                    'video_id': video_id,
                                    'url': f"https://www.youtube.com/watch?v={video_id}",
                                    'title': snippet['title'],
                                    'description': snippet['description'][:500],
                                    'channel_title': snippet['channelTitle'],
                                    'published_at': snippet['publishedAt'],
                                    'thumbnail': snippet['thumbnails']['high']['url'],
                                    'query': query,
                                    'search_strategy': strategy,
                                    'page_number': state[query]["page_count"] + 1,
                                    'found_at': datetime.now().isoformat(),
                                    **video_details,
                                }
                                page_videos.append(video_info)
                                results[query].append(video_info)

                            state[query]["page_count"] += 1
                            self.logger.info(
                                f"[{strategy}] '{query}' page {state[query]['page_count']}: "
                                f"+{len(page_videos)} new (query total {len(results[query])})"
                            )

                            state[query]["next_page_token"] = search_response.get('nextPageToken')
                            if not state[query]["next_page_token"]:
                                self.logger.info(
                                    f"No more pages for '{query}' strategy '{strategy}' after "
                                    f"{state[query]['page_count']} pages"
                                )
                                state[query]["exhausted"] = True
                            elif state[query]["page_count"] >= max_pages_needed:
                                state[query]["exhausted"] = True

                            # Global cap short-circuits the inner query loop.
                            if _total_count() >= global_cap:
                                for q in queries:
                                    state[q]["exhausted"] = True
                                break

                            time.sleep(0.5)

                        except HttpError as e:
                            self.logger.error(
                                f"YouTube API error for '{query}' strategy '{strategy}' "
                                f"page {state[query]['page_count']}: {e}"
                            )
                            if e.resp.status == 403:
                                error_details = json.loads(e.content.decode('utf-8')).get('error', {}).get('errors', [])
                                if any(err.get('reason') == 'quotaExceeded' for err in error_details):
                                    self.logger.error("FATAL: YouTube API quota exceeded. Terminating.")
                                    sys.exit(1)
                            state[query]["exhausted"] = True
                        except Exception as e:
                            self.logger.error(
                                f"Error searching '{query}' strategy '{strategy}' "
                                f"page {state[query]['page_count']}: {e}"
                            )
                            state[query]["exhausted"] = True

                # Small pause between strategies, matching the depth-first version.
                time.sleep(1)

        except Exception as e:
            self.logger.error(f"Error in round-robin search: {e}")

        # Enforce the global cap — total across all queries. A single fetched page
        # can add up to max_results_per_search (50) items, so after we trip the cap
        # we may have overshot by < 50. Trim fairly: drop the latest-appended entries
        # from whichever query currently holds the most videos until the total fits.
        while _total_count() > global_cap:
            biggest = max(results, key=lambda q: len(results[q]))
            if not results[biggest]:
                break
            results[biggest].pop()

        total = _total_count()
        self.logger.info(
            f"Round-robin search done: {total} unique videos total (cap {global_cap}). "
            f"Per-query counts: {dict((q, len(results[q])) for q in queries)}"
        )
        return results

    def discover_channel_videos(self, channel_id: str, max_videos: int = 20) -> List[Dict]:
        """Discover videos from a specific channel that produces travel content"""
        videos = []
        
        try:
            # Search for videos from this channel
            search_response = self.youtube_service.search().list(
                channelId=channel_id,
                part='id,snippet',
                maxResults=max_videos,
                order='date',
                type='video',
                videoDuration='short',
                publishedAfter='2022-01-01T00:00:00Z'
            ).execute()
            
            for item in search_response.get('items', []):
                video_id = item['id']['videoId']
                snippet = item['snippet']
                
                # Filter for travel related content if keywords are provided
                if self.country_config.channel_filter_keywords:
                    title_lower = snippet['title'].lower()
                    desc_lower = snippet['description'].lower()
                    
                    if any(keyword.lower() in title_lower or keyword.lower() in desc_lower 
                          for keyword in self.country_config.channel_filter_keywords):
                        video_details = self.get_video_details(video_id)
                        
                        video_info = {
                            'video_id': video_id,
                            'url': f"https://www.youtube.com/watch?v={video_id}",
                            'title': snippet['title'],
                            'description': snippet['description'][:500],
                            'channel_title': snippet['channelTitle'],
                            'published_at': snippet['publishedAt'],
                            'thumbnail': snippet['thumbnails']['high']['url'],
                            'query': f"channel:{channel_id}",
                            'search_strategy': 'channel_discovery',
                            'found_at': datetime.now().isoformat(),
                            **video_details
                        }
                        
                        videos.append(video_info)
                else:
                    # If no filter keywords, include all videos from channel
                    video_details = self.get_video_details(video_id)
                    
                    video_info = {
                        'video_id': video_id,
                        'url': f"https://www.youtube.com/watch?v={video_id}",
                        'title': snippet['title'],
                        'description': snippet['description'][:500],
                        'channel_title': snippet['channelTitle'],
                        'published_at': snippet['publishedAt'],
                        'thumbnail': snippet['thumbnails']['high']['url'],
                        'query': f"channel:{channel_id}",
                        'search_strategy': 'channel_discovery',
                        'found_at': datetime.now().isoformat(),
                        **video_details
                    }
                    
                    videos.append(video_info)
            
            self.logger.info(f"Found {len(videos)} {self.country_config.country_name} travel videos from channel {channel_id}")
            
        except Exception as e:
            self.logger.error(f"Error discovering videos from channel {channel_id}: {e}")
        
        return videos
        
    def get_video_details(self, video_id: str) -> Dict:
        """Get detailed video information"""
        details = {
            'duration': 0,
            'view_count': 0,
            'like_count': 0,
            'comment_count': 0,
            'category_id': '',
            'tags': []
        }
        
        try:
            # Get video details
            video_response = self.youtube_service.videos().list(
                part='statistics,contentDetails,snippet',
                id=video_id
            ).execute()
            
            if video_response['items']:
                video = video_response['items'][0]
                stats = video.get('statistics', {})
                content_details = video.get('contentDetails', {})
                snippet = video.get('snippet', {})
                
                # Parse duration (ISO 8601 format)
                duration_str = content_details.get('duration', 'PT0S')
                details['duration'] = self.parse_duration(duration_str)
                
                # Get statistics
                details['view_count'] = int(stats.get('viewCount', 0))
                details['like_count'] = int(stats.get('likeCount', 0))
                details['comment_count'] = int(stats.get('commentCount', 0))
                
                # Get additional info
                details['category_id'] = snippet.get('categoryId', '')
                details['tags'] = snippet.get('tags', [])
                
        except Exception as e:
            self.logger.warning(f"Error getting details for video {video_id}: {e}")
            
        return details
        
    def parse_duration(self, duration_str: str) -> int:
        """Parse ISO 8601 duration to seconds"""
        import re
        
        # Parse PT1H2M3S format
        pattern = r'PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?'
        match = re.match(pattern, duration_str)
        
        if match:
            hours = int(match.group(1) or 0)
            minutes = int(match.group(2) or 0)
            seconds = int(match.group(3) or 0)
            return hours * 3600 + minutes * 60 + seconds
        
        return 0
    
    def download_thumbnail(self, video_info: Dict) -> Optional[str]:
        """
        Download thumbnail image from YouTube
        
        Args:
            video_info: Dictionary containing video information with 'thumbnail' URL and 'video_id'
            
        Returns:
            Path to downloaded thumbnail file, or None if download failed
        """
        try:
            thumbnail_url = video_info.get('thumbnail')
            if not thumbnail_url:
                self.logger.warning(f"No thumbnail URL found for video {video_info.get('video_id')}")
                return None
            
            video_id = video_info['video_id']
            
            # Create thumbnails directory
            thumbnails_dir = os.path.join(self.output_dir, 'thumbnails')
            os.makedirs(thumbnails_dir, exist_ok=True)
            
            # Determine file extension from URL (default to jpg)
            # YouTube thumbnails are typically jpg
            file_extension = '.jpg'
            if '.png' in thumbnail_url.lower():
                file_extension = '.png'
            elif '.webp' in thumbnail_url.lower():
                file_extension = '.webp'
            
            thumbnail_path = os.path.join(thumbnails_dir, f'{video_id}{file_extension}')
            
            # Download thumbnail
            self.logger.info(f"Downloading thumbnail for video {video_id}...")
            response = requests.get(thumbnail_url, timeout=10, stream=True)
            response.raise_for_status()
            
            # Save thumbnail to file
            with open(thumbnail_path, 'wb') as f:
                for chunk in response.iter_content(chunk_size=8192):
                    f.write(chunk)
            
            self.logger.info(f"Successfully downloaded thumbnail: {thumbnail_path}")
            return thumbnail_path
            
        except Exception as e:
            self.logger.warning(f"Failed to download thumbnail for video {video_info.get('video_id')}: {e}")
            return None
        
    def _fetch_video(self, video_info: Dict) -> Optional[str]:
        """Network-bound first half of download_video: invoke yt-dlp and return
        the path of the downloaded file. Returns None on failure (caller should
        persist the failure via the manifest). Splitting the old monolithic
        download_video this way lets the search loop prefetch video N+1 while
        the previous video is still being ffmpeg-processed and uploaded."""
        video_url = video_info['url']
        video_id = video_info['video_id']
        try:
            videos_dir = os.path.join(self.output_dir, 'videos')
            os.makedirs(videos_dir, exist_ok=True)

            ydl_opts = {
                'format': 'best[height<=720]',  # Limit to 720p for Shorts
                'outtmpl': os.path.join(videos_dir, f'{video_id}.%(ext)s'),
                'proxy': self.proxy if self.proxy else None,
                'writesubtitles': False,
                'writeautomaticsub': False,
                'ignoreerrors': True,
                'no_warnings': False,
            }

            with yt_dlp.YoutubeDL(ydl_opts) as ydl:
                ydl.download([video_url])

            # Find the actual downloaded file (yt-dlp may use different extensions)
            downloaded_file = None
            for ext in ['.mp4', '.webm', '.mkv', '.avi', '.mov']:
                potential_file = os.path.join(videos_dir, f'{video_id}{ext}')
                if os.path.exists(potential_file):
                    downloaded_file = potential_file
                    break
            if not downloaded_file:
                matching_files = glob.glob(os.path.join(videos_dir, f'{video_id}.*'))
                if matching_files:
                    downloaded_file = matching_files[0]

            if not downloaded_file:
                error_msg = f"Could not find downloaded file for video {video_id}"
                self.logger.error(error_msg)
                video_info.update({
                    'download_status': 'failed',
                    'error': error_msg,
                    'failed_at': datetime.now().isoformat(),
                })
                return None

            video_info.update({
                'download_status': 'success',
                'downloaded_at': datetime.now().isoformat(),
            })
            self.logger.info(f"Found downloaded file: {downloaded_file}")
            return downloaded_file

        except Exception as e:
            self.logger.error(f"Error fetching video {video_url}: {e}")
            video_info.update({
                'download_status': 'failed',
                'processing_status': 'skipped',
                'gcs_upload_status': 'skipped',
                'error': str(e),
                'failed_at': datetime.now().isoformat(),
            })
            return None

    def _process_and_upload_video(self, video_info: Dict, downloaded_file: str) -> bool:
        """CPU/IO-bound second half of download_video: ffprobe → upload original →
        ffmpeg re-encode → upload compressed → thumbnail → manifest write.
        Always records the video in the manifest (success or failure)."""
        video_id = video_info['video_id']
        try:
            # Get original video info before processing
            original_video_info = self.video_processor.get_video_info(downloaded_file)

            # Upload original video to GCS before processing (if GCS upload is enabled)
            if self.gcs_uploader:
                self.logger.info(f"Uploading original video {video_id} to GCS...")
                original_upload_result = self.gcs_uploader.upload_original_video(
                    downloaded_file,
                    video_id,
                    metadata={
                        'title': video_info['title'],
                        'channel_title': video_info.get('channel_title', ''),
                        'published_at': video_info.get('published_at', ''),
                        'view_count': video_info.get('view_count', 0),
                        'duration': video_info.get('duration', 0),
                        'search_query': video_info.get('query', ''),
                        'original_resolution': f"{original_video_info['width']}x{original_video_info['height']}",
                        'original_fps': str(original_video_info['fps']),
                        'original_size': str(original_video_info['size'])
                    }
                )

                if original_upload_result['success']:
                    video_info.update({
                        'original_gcs_upload_status': 'success',
                        'original_gcs_path': original_upload_result['gcs_path'],
                        'original_gcs_public_url': original_upload_result['public_url'],
                        'original_gcs_uploaded_at': original_upload_result['uploaded_at']
                    })
                    self.logger.info(f"Successfully uploaded original video {video_id} to GCS: {original_upload_result['public_url']}")
                else:
                    video_info.update({
                        'original_gcs_upload_status': 'failed',
                        'original_gcs_upload_error': original_upload_result.get('error', 'Unknown error')
                    })
                    self.logger.warning(f"Failed to upload original video {video_id} to GCS: {original_upload_result.get('error')}")
                    # Continue with processing even if original upload failed
            else:
                video_info['original_gcs_upload_status'] = 'skipped'

            # Process video with ffmpeg if enabled
            if self.enable_video_processing:
                self.logger.info(f"Processing video {video_id} with ffmpeg...")
                processing_result = self.video_processor.process_video(
                    downloaded_file,
                    video_id,
                    delete_original=self.cleanup_original
                )

                if processing_result['success']:
                    video_info.update({
                        'processing_status': 'success',
                        'processed_path': processing_result['processed_path'],
                        'original_resolution': f"{processing_result['original_info']['width']}x{processing_result['original_info']['height']}",
                        'original_fps': processing_result['original_info']['fps'],
                        'processed_resolution': f"{processing_result['processed_info']['width']}x{processing_result['processed_info']['height']}",
                        'processed_fps': processing_result['processed_info']['fps'],
                        'compression_ratio': processing_result['compression_ratio'],
                        'original_deleted': processing_result.get('original_deleted', False),
                        'processed_at': processing_result['processed_at']
                    })

                    # Upload to GCS if enabled and processing was successful
                    if self.gcs_uploader and processing_result['processed_path']:
                        self.logger.info(f"Uploading processed video {video_id} to GCS...")
                        upload_result = self.gcs_uploader.upload_video(
                            processing_result['processed_path'],
                            video_id,
                            metadata={
                                'title': video_info['title'],
                                'channel_title': video_info.get('channel_title', ''),
                                'published_at': video_info.get('published_at', ''),
                                'view_count': video_info.get('view_count', 0),
                                'duration': video_info.get('duration', 0),
                                'search_query': video_info.get('query', ''),
                                'original_resolution': f"{processing_result['original_info']['width']}x{processing_result['original_info']['height']}",
                                'processed_resolution': f"{processing_result['processed_info']['width']}x{processing_result['processed_info']['height']}",
                                'compression_ratio': processing_result['compression_ratio']
                            }
                        )

                        if upload_result['success']:
                            video_info.update({
                                'gcs_upload_status': 'success',
                                'gcs_path': upload_result['gcs_path'],
                                'gcs_public_url': upload_result['public_url'],
                                'gcs_uploaded_at': upload_result['uploaded_at']
                            })
                            self.logger.info(f"Successfully uploaded video {video_id} to GCS: {upload_result['public_url']}")

                            # Download and upload thumbnail
                            thumbnail_path = self.download_thumbnail(video_info)
                            if thumbnail_path and self.gcs_uploader:
                                thumbnail_upload_result = self.gcs_uploader.upload_thumbnail(
                                    thumbnail_path,
                                    video_id,
                                    metadata={
                                        'title': video_info['title'],
                                        'channel_title': video_info.get('channel_title', ''),
                                        'video_id': video_id
                                    }
                                )
                                if thumbnail_upload_result['success']:
                                    video_info.update({
                                        'thumbnail_upload_status': 'success',
                                        'thumbnail_gcs_path': thumbnail_upload_result['gcs_path'],
                                        'thumbnail_public_url': thumbnail_upload_result['public_url'],
                                        'thumbnail_uploaded_at': thumbnail_upload_result['uploaded_at']
                                    })
                                    self.logger.info(f"Successfully uploaded thumbnail {video_id} to GCS: {thumbnail_upload_result['public_url']}")

                                    # Delete local thumbnail after successful upload
                                    try:
                                        os.remove(thumbnail_path)
                                        video_info['local_thumbnail_deleted'] = True
                                    except Exception as e:
                                        self.logger.warning(f"Failed to delete local thumbnail: {e}")
                                        video_info['local_thumbnail_deleted'] = False
                                else:
                                    video_info.update({
                                        'thumbnail_upload_status': 'failed',
                                        'thumbnail_upload_error': thumbnail_upload_result.get('error', 'Unknown error')
                                    })
                                    self.logger.warning(f"Failed to upload thumbnail {video_id} to GCS: {thumbnail_upload_result.get('error')}")

                            # Delete local processed file after successful upload
                            try:
                                os.remove(processing_result['processed_path'])
                                video_info['local_processed_deleted'] = True
                                self.logger.info(f"Deleted local processed file: {processing_result['processed_path']}")
                            except Exception as e:
                                self.logger.warning(f"Failed to delete local processed file: {e}")
                                video_info['local_processed_deleted'] = False
                        else:
                            video_info.update({
                                'gcs_upload_status': 'failed',
                                'gcs_upload_error': upload_result['error']
                            })
                            self.logger.error(f"Failed to upload video {video_id} to GCS: {upload_result['error']}")
                    else:
                        video_info['gcs_upload_status'] = 'skipped'

                    self.logger.info(f"Successfully processed video: {video_info['title']}")
                else:
                    video_info.update({
                        'processing_status': 'failed',
                        'processing_error': processing_result['error']
                    })
                    self.logger.error(f"Failed to process video {video_id}: {processing_result['error']}")
            else:
                video_info['processing_status'] = 'skipped'
                video_info['gcs_upload_status'] = 'skipped'

            # Save to manifest (locked — manifest can be mutated by the fetcher thread
            # too when it records a failed fetch in the pipelined loop).
            with self._manifest_lock:
                self.manifest_manager.add_video(video_info)

            self.logger.info(f"Successfully downloaded: {video_info['title']}")
            return True

        except Exception as e:
            self.logger.error(f"Error processing video {video_id}: {e}")
            video_info['processing_status'] = 'failed'
            video_info['gcs_upload_status'] = 'skipped'
            video_info['error'] = str(e)
            video_info['failed_at'] = datetime.now().isoformat()
            with self._manifest_lock:
                self.manifest_manager.add_video(video_info)
            return False

    def download_video(self, video_info: Dict) -> bool:
        """Sequential facade preserved for backward compatibility: fetch then
        process+upload. The pipelined loop in _process_search_results_for_query
        calls the two halves separately so it can overlap fetch(N+1) with
        process(N)."""
        downloaded_file = self._fetch_video(video_info)
        if downloaded_file is None:
            # Mirror legacy behaviour: a fetch failure is still recorded in the manifest.
            video_info.setdefault('processing_status', 'skipped')
            video_info.setdefault('gcs_upload_status', 'skipped')
            with self._manifest_lock:
                self.manifest_manager.add_video(video_info)
            return False
        return self._process_and_upload_video(video_info, downloaded_file)

    def process_query(self, query: str):
        """Process a single search query: search, extract metadata, and download videos"""
        self.logger.info(f"Processing query: {query}")
        
        # Search for videos
        videos = self.search_videos_by_query(query)
        
        if not videos:
            self.logger.warning(f"No videos found for query: {query}")
            return
        
        # Filter out videos that have already been processed (if enabled)
        new_videos = []
        skipped_count = 0
        
        for video_info in videos:
            video_id = video_info['video_id']
            
            # Check if video already exists in manifest (if skipping is enabled)
            if self.skip_existing_videos and self.manifest_manager.video_exists(video_id):
                self.logger.info(f"Skipping already processed video: {video_info['title']} (ID: {video_id})")
                skipped_count += 1
            else:
                new_videos.append(video_info)
        
        self.logger.info(f"Found {len(videos)} videos, {skipped_count} already processed, {len(new_videos)} new videos to process")
        
        if not new_videos:
            self.logger.info(f"All videos for query '{query}' have already been processed")
            return
            
        # Process each new video
        for i, video_info in enumerate(new_videos):
            self.logger.info(f"Processing video {i+1}/{len(new_videos)}: {video_info['title']}")
            
            # Download video
            success = self.download_video(video_info)
            
            if success:
                self.logger.info(f"Successfully processed video: {video_info['title']}")
            else:
                self.logger.error(f"Failed to process video: {video_info['title']}")
                
            # Add delay between downloads to avoid rate limiting
            time.sleep(self.download_delay)
    
    def process_query_with_progress(self, query: str):
        """Process a single search query with progress tracking (depth-first: search+download for one query)."""
        self.logger.info(f"Processing query: {query}")

        # Search for videos (depth-first; kept for backward compatibility)
        videos = self.search_videos_by_query(query)

        if not videos:
            self.logger.warning(f"No videos found for query: {query}")
            return

        self._process_search_results_for_query(query, videos)

    def _process_search_results_for_query(self, query: str, videos: List[Dict]):
        """Filter already-seen videos, update progress, and download the remaining videos for a query.

        Shared by both the depth-first path (process_query_with_progress) and the
        round-robin path (run() after search_all_queries_round_robin).
        """
        if not videos:
            self.logger.warning(f"No videos to process for query: {query}")
            return

        # Filter out videos already in the manifest (if skipping is enabled)
        new_videos = []
        skipped_count = 0
        for video_info in videos:
            video_id = video_info['video_id']
            if self.skip_existing_videos and self.manifest_manager.video_exists(video_id):
                self.logger.info(f"Skipping already processed video: {video_info['title']} (ID: {video_id})")
                skipped_count += 1
            else:
                new_videos.append(video_info)

        self.logger.info(
            f"Query '{query}': found {len(videos)} videos, "
            f"{skipped_count} already processed, {len(new_videos)} new to process"
        )

        if self.progress_manager:
            self.progress_manager.update_hashtag_progress(
                query,
                videos_found=len(videos),
                videos_processed=len(new_videos),
                videos_skipped=skipped_count,
            )

        if not new_videos:
            self.logger.info(f"All videos for query '{query}' have already been processed")
            return

        # Pipelined download: a fetcher thread runs yt-dlp for video N+1 while the
        # main thread ffmpeg-processes + uploads video N. Queue size 1 is enough —
        # we only want to keep one video "ahead" so disk usage stays bounded.
        fetch_queue: "queue.Queue[object]" = queue.Queue(maxsize=1)
        SENTINEL = object()
        total = len(new_videos)

        def fetcher():
            try:
                for i, vi in enumerate(new_videos):
                    # admin: cancel-awareness — stop fetching further videos.
                    if self._is_cancelled():
                        self.logger.info(f"cancel requested — fetcher stopping before {i+1}/{total}")
                        break
                    self.logger.info(f"[fetch] {i+1}/{total} for '{query}': {vi['title']}")
                    downloaded_file = self._fetch_video(vi)
                    fetch_queue.put((i, vi, downloaded_file))
            except Exception as e:
                self.logger.error(f"Fetcher thread crashed for '{query}': {e}")
            finally:
                fetch_queue.put(SENTINEL)

        fetcher_thread = threading.Thread(
            target=fetcher, name=f"ytdl-fetch-{query[:20]}", daemon=True
        )
        fetcher_thread.start()

        try:
            while True:
                # admin: cancel-awareness — drain the queue quickly and exit.
                if self._is_cancelled():
                    self.logger.info("cancel requested — consumer draining queue and stopping")
                    # Drain remaining items so the fetcher thread can exit cleanly.
                    try:
                        while True:
                            item = fetch_queue.get_nowait()
                            if item is SENTINEL:
                                break
                    except queue.Empty:
                        pass
                    break
                item = fetch_queue.get()
                if item is SENTINEL:
                    break
                idx, video_info, downloaded_file = item
                if downloaded_file is None:
                    self.logger.error(
                        f"[process] {idx+1}/{total} for '{query}': fetch failed for '{video_info['title']}'"
                    )
                    # Record the fetch failure in the manifest (fetcher already set the
                    # failure fields on video_info; we just persist them).
                    video_info.setdefault('processing_status', 'skipped')
                    video_info.setdefault('gcs_upload_status', 'skipped')
                    with self._manifest_lock:
                        self.manifest_manager.add_video(video_info)
                    continue
                self.logger.info(
                    f"[process] {idx+1}/{total} for '{query}': {video_info['title']}"
                )
                try:
                    success = self._process_and_upload_video(video_info, downloaded_file)
                    if success:
                        self.logger.info(f"Done: {video_info['title']}")
                    else:
                        self.logger.error(f"Process/upload failed: {video_info['title']}")
                except Exception as e:
                    self.logger.error(f"Unexpected error processing {video_info['title']}: {e}")
                time.sleep(self.download_delay)
        finally:
            fetcher_thread.join()
            
    def run(self):
        """Main execution method with comprehensive travel content discovery and resume functionality"""
        try:
            self.logger.info(f"Starting Enhanced YouTube {self.country_config.country_name} Travel Video Downloader")
            self.logger.info(f"Search strategies: {self.search_strategies}")
            self.logger.info(f"Max videos per search term: {self.max_videos_per_search_term}")
            self.logger.info(f"Total hashtags: {len(self.country_config.hashtags)}")
            self.logger.info(f"Channel discovery enabled: {self.enable_channel_discovery}")
            self.logger.info(f"Resume functionality enabled: {self.enable_resume}")
            
            # Setup YouTube service
            self.setup_youtube_service()
            
            # Check for resume capability
            resume_info = None
            if self.progress_manager:
                resume_info = self.progress_manager.get_resume_info()
                if resume_info['can_resume']:
                    self.logger.info("=== RESUMING PREVIOUS SESSION ===")
                    self.logger.info(self.progress_manager.get_progress_summary())
                else:
                    self.logger.info("=== STARTING NEW SESSION ===")
            
            # Phase 1: Process hashtag searches
            self.logger.info("=== PHASE 1: Hashtag-based Search ===")
            
            # Initialize hashtag progress if starting fresh
            if not resume_info or not resume_info['can_resume']:
                if self.progress_manager:
                    self.progress_manager.start_hashtag_phase(len(self.country_config.hashtags))
            
            # Determine starting point for hashtags
            start_index = 0
            if resume_info and resume_info['can_resume'] and resume_info['current_phase'] == 'hashtag_search':
                start_index = resume_info['hashtag_index']
                self.logger.info(f"Resuming hashtag search from index {start_index}")
            
            # Collect hashtags still pending (resume-safe): start_index honours the
            # saved resume cursor; completed ones are filtered out explicitly.
            pending_hashtags = [
                self.country_config.hashtags[i]
                for i in range(start_index, len(self.country_config.hashtags))
                if not (self.progress_manager and self.progress_manager.is_hashtag_completed(self.country_config.hashtags[i]))
            ]

            if pending_hashtags:
                # Phase 1a: round-robin SEARCH across all pending hashtags first.
                # This ensures page 1 of every hashtag is fetched before page 2 of
                # the first hashtag, so an early crash/quota-exceed leaves us with
                # broad coverage rather than depth on a single hashtag.
                self.logger.info(
                    f"Phase 1a: round-robin search across {len(pending_hashtags)} pending hashtag(s) "
                    f"before any downloads"
                )
                videos_by_query = self.search_all_queries_round_robin(pending_hashtags)

                # Phase 1b: DOWNLOAD each hashtag's videos in the original order.
                # Hashtags are marked complete only after their downloads finish,
                # preserving resume semantics.
                for idx, hashtag in enumerate(pending_hashtags):
                    # admin: cancel-awareness — stop before starting the next hashtag.
                    if self._is_cancelled():
                        self.logger.info("cancel requested — stopping hashtag download loop")
                        break
                    self.logger.info(
                        f"Phase 1b: downloading videos for hashtag {idx+1}/{len(pending_hashtags)}: '{hashtag}'"
                    )
                    self._process_search_results_for_query(hashtag, videos_by_query.get(hashtag, []))

                    if self.progress_manager:
                        self.progress_manager.complete_hashtag(hashtag)

                    if idx < len(pending_hashtags) - 1:
                        self.logger.info(f"Waiting {self.hashtag_delay} seconds before next hashtag...")
                        time.sleep(self.hashtag_delay)
            
            # Phase 2: Channel discovery (if enabled)
            if self.enable_channel_discovery and self.country_config.travel_channels:
                self.logger.info("=== PHASE 2: Channel Discovery ===")
                
                # Initialize channel progress if starting fresh
                if not resume_info or resume_info['current_phase'] != 'channel_discovery':
                    if self.progress_manager:
                        self.progress_manager.start_channel_phase(len(self.country_config.travel_channels))
                
                # Determine starting point for channels
                start_index = 0
                if resume_info and resume_info['can_resume'] and resume_info['current_phase'] == 'channel_discovery':
                    start_index = resume_info['channel_index']
                    self.logger.info(f"Resuming channel discovery from index {start_index}")
                
                for i in range(start_index, len(self.country_config.travel_channels)):
                    channel_id = self.country_config.travel_channels[i]
                    
                    # Skip if already completed (for resume)
                    if self.progress_manager and self.progress_manager.is_channel_completed(channel_id):
                        self.logger.info(f"Skipping completed channel: {channel_id}")
                        continue
                    
                    self.logger.info(f"Discovering videos from channel {i+1}/{len(self.country_config.travel_channels)}: {channel_id}")
                    
                    try:
                        # Discover videos from this channel
                        channel_videos = self.discover_channel_videos(channel_id, self.max_videos_per_channel)
                        
                        # Filter out videos that have already been processed
                        new_channel_videos = []
                        skipped_count = 0
                        
                        for video_info in channel_videos:
                            video_id = video_info['video_id']
                            
                            if self.skip_existing_videos and self.manifest_manager.video_exists(video_id):
                                self.logger.info(f"Skipping already processed channel video: {video_info['title']} (ID: {video_id})")
                                skipped_count += 1
                            else:
                                new_channel_videos.append(video_info)
                        
                        self.logger.info(f"Found {len(channel_videos)} channel videos, {skipped_count} already processed, {len(new_channel_videos)} new videos")
                        
                        # Update progress
                        if self.progress_manager:
                            self.progress_manager.update_channel_progress(
                                channel_id, 
                                videos_found=len(channel_videos),
                                videos_processed=len(new_channel_videos),
                                videos_skipped=skipped_count
                            )
                        
                        # Process new videos from this channel
                        for j, video_info in enumerate(new_channel_videos):
                            self.logger.info(f"Processing channel video {j+1}/{len(new_channel_videos)}: {video_info['title']}")
                            
                            success = self.download_video(video_info)
                            
                            if success:
                                self.logger.info(f"Successfully processed channel video: {video_info['title']}")
                            else:
                                self.logger.error(f"Failed to process channel video: {video_info['title']}")
                            
                            # Add delay between downloads
                            time.sleep(self.download_delay)
                        
                        # Mark channel as completed
                        if self.progress_manager:
                            self.progress_manager.complete_channel(channel_id)
                        
                        # Delay between channels
                        if i < len(self.country_config.travel_channels) - 1:
                            self.logger.info(f"Waiting {self.hashtag_delay} seconds before next channel...")
                            time.sleep(self.hashtag_delay)
                            
                    except Exception as e:
                        self.logger.error(f"Error processing channel {channel_id}: {e}")
                        continue
            
            self.logger.info("=== COMPREHENSIVE DOWNLOAD PROCESS COMPLETED! ===")
            self.logger.info(f"Total videos in manifest: {self.manifest_manager.get_video_count()}")
            self.logger.info(f"Successfully downloaded: {len(self.manifest_manager.get_successful_downloads())}")
            
            # Show final progress summary
            if self.progress_manager:
                self.logger.info(self.progress_manager.get_progress_summary())
                
        except Exception as e:
            self.logger.error(f"Error in main execution: {e}")
            # Save progress even on error
            if self.progress_manager:
                self.progress_manager.save_progress()
                self.logger.info("Progress saved. You can resume from where you left off.")
        finally:
            self.logger.info("Enhanced downloader finished")
    
    def clear_progress(self):
        """Clear progress file to start fresh"""
        if self.progress_manager:
            self.progress_manager.clear_progress()
            self.logger.info("Progress cleared. Next run will start from the beginning.")
        else:
            self.logger.warning("Progress manager not enabled. Cannot clear progress.")

