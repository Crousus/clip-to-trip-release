#!/usr/bin/env python3
"""
Simple YouTube Korea Travel Video Downloader
Downloads YouTube videos related to Korean travel using OAuth2 authentication
"""

import os
import json
import time
import pickle
import subprocess
import shutil
from datetime import datetime
from google.auth.transport.requests import Request
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
import yt_dlp


# Configuration
SCOPES = ["https://www.googleapis.com/auth/youtube.readonly"]
CLIENT_SECRETS_FILE = "client-secret.json"
API_SERVICE_NAME = "youtube"
API_VERSION = "v3"

# Korean travel search terms
SEARCH_TERMS = [
    'korea travel',
    'korea trip',
    'seoul travel',
    'busan travel',
    'jeju travel',
    'korean food',
    'korean culture',
    'korea sightseeing',
    'korea tourism',
    'visit korea'
]

# Output directory
OUTPUT_DIR = 'downloads'
VIDEOS_DIR = os.path.join(OUTPUT_DIR, 'videos')
MANIFEST_FILE = os.path.join(OUTPUT_DIR, 'manifest.json')


def setup_directories():
    """Create necessary directories"""
    os.makedirs(VIDEOS_DIR, exist_ok=True)


def youtube_authenticate():
    """Handles the OAuth 2.0 authentication process."""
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
            flow = InstalledAppFlow.from_client_secrets_file(CLIENT_SECRETS_FILE, SCOPES)
            creds = flow.run_local_server(port=0)
        # Save the credentials for the next run
        with open("token.pickle", "wb") as token:
            pickle.dump(creds, token)
            
    return build(API_SERVICE_NAME, API_VERSION, credentials=creds)


def youtube_search(query, max_results=25):
    """Search for videos using YouTube Data API"""
    youtube = youtube_authenticate()
    
    try:
        search_response = youtube.search().list(
            q=query,
            part='id,snippet',
            maxResults=max_results,
            type='video',
            order='relevance'
        ).execute()
        
        videos = []
        for search_result in search_response.get('items', []):
            if search_result['id']['kind'] == 'youtube#video':
                video_info = {
                    'video_id': search_result['id']['videoId'],
                    'title': search_result['snippet']['title'],
                    'description': search_result['snippet']['description'][:500],
                    'channel_title': search_result['snippet']['channelTitle'],
                    'published_at': search_result['snippet']['publishedAt'],
                    'thumbnail': search_result['snippet']['thumbnails']['high']['url'],
                    'url': f"https://www.youtube.com/watch?v={search_result['id']['videoId']}",
                    'search_query': query,
                    'found_at': datetime.now().isoformat()
                }
                videos.append(video_info)
        
        return videos
        
    except HttpError as e:
        print(f'YouTube API error: {e}')
        return []


def get_video_details(video_id):
    """Get additional video details"""
    youtube = youtube_authenticate()
    
    try:
        video_response = youtube.videos().list(
            part='statistics,contentDetails',
            id=video_id
        ).execute()
        
        if video_response['items']:
            video = video_response['items'][0]
            stats = video.get('statistics', {})
            content_details = video.get('contentDetails', {})
            
            return {
                'view_count': int(stats.get('viewCount', 0)),
                'like_count': int(stats.get('likeCount', 0)),
                'comment_count': int(stats.get('commentCount', 0)),
                'duration': content_details.get('duration', 'PT0S')
            }
    except HttpError as e:
        print(f'Error getting video details: {e}')
    
    return {}


def download_video(video_info):
    """Download video using yt-dlp"""
    video_id = video_info['video_id']
    video_url = video_info['url']
    
    ydl_opts = {
        'format': 'best[height<=720]',
        'outtmpl': os.path.join(VIDEOS_DIR, f'{video_id}.%(ext)s'),
        'ignoreerrors': True,
    }
    
    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            ydl.download([video_url])
        
        # Resolve the downloaded file path (extension may vary)
        downloaded_file = None
        for name in os.listdir(VIDEOS_DIR):
            if name.startswith(video_id + "."):
                downloaded_file = os.path.join(VIDEOS_DIR, name)
                break

        video_info['download_status'] = 'success'
        video_info['downloaded_at'] = datetime.now().isoformat()
        video_info['download_path'] = downloaded_file or ''
        print(f"✅ Downloaded: {video_info['title']}")

        # Post-process: compress to 720p @ 10fps using ffmpeg
        compress_video(downloaded_file, video_id, video_info)
        return True
        
    except Exception as e:
        video_info['download_status'] = 'failed'
        video_info['error'] = str(e)
        video_info['failed_at'] = datetime.now().isoformat()
        print(f"❌ Failed to download: {video_info['title']} - {e}")
        return False


def compress_video(input_path: str, video_id: str, video_info: dict):
    """Compress video to 720p and 10fps using ffmpeg, save as compressed_{video_id}.mp4"""
    if not input_path or not os.path.exists(input_path):
        print("⚠️  Skipping compression: downloaded file not found")
        return

    if not shutil.which('ffmpeg'):
        print("⚠️  ffmpeg not found in PATH. Skipping compression.")
        return

    output_path = os.path.join(VIDEOS_DIR, f"compressed_{video_id}.mp4")

    # Build ffmpeg command: scale height to 720 preserving aspect, set fps to 10
    # Use libx264 + aac for broad compatibility
    cmd = [
        'ffmpeg', '-y',
        '-i', input_path,
        '-vf', 'scale=-2:720,fps=10',
        '-c:v', 'libx264', '-preset', 'fast', '-crf', '28',
        '-c:a', 'aac', '-b:a', '128k',
        output_path
    ]

    try:
        subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        video_info['compressed_path'] = output_path
        video_info['compressed_at'] = datetime.now().isoformat()
        print(f"🗜️  Compressed -> {output_path}")
    except subprocess.CalledProcessError as e:
        print("❌ ffmpeg compression failed")
        # Print a short tail of stderr for quick diagnostics
        err = e.stderr.decode(errors='ignore') if e.stderr else ''
        print(err.splitlines()[-1] if err else '')
        video_info['compression_error'] = 'ffmpeg_failed'


def save_to_manifest(video_info):
    """Save video info to manifest file"""
    manifest = []
    
    # Load existing manifest
    if os.path.exists(MANIFEST_FILE):
        with open(MANIFEST_FILE, 'r', encoding='utf-8') as f:
            manifest = json.load(f)
    
    # Add new video (avoid duplicates)
    video_exists = any(v.get('video_id') == video_info['video_id'] for v in manifest)
    if not video_exists:
        manifest.append(video_info)
    
    # Save manifest
    with open(MANIFEST_FILE, 'w', encoding='utf-8') as f:
        json.dump(manifest, f, indent=2, ensure_ascii=False)


def main():
    """Main function"""
    print("YouTube Korea Travel Video Downloader")
    print("=" * 50)
    
    if not os.path.exists(CLIENT_SECRETS_FILE):
        print("❌ Please download client_secret.json from Google Cloud Console!")
        print("1. Go to Google Cloud Console")
        print("2. Enable YouTube Data API v3")
        print("3. Create OAuth 2.0 credentials")
        print("4. Download as client_secret.json")
        return
    
    setup_directories()
    
    all_videos = []
    
    # Search for videos
    for query in SEARCH_TERMS:
        print(f"\n🔍 Searching for: {query}")
        videos = youtube_search(query, max_results=20)
        
        if videos:
            print(f"Found {len(videos)} videos")
            
            # Get additional details and download
            for i, video_info in enumerate(videos):
                print(f"Processing {i+1}/{len(videos)}: {video_info['title']}")
                
                # Get video details
                details = get_video_details(video_info['video_id'])
                video_info.update(details)
                
                # Download video
                download_video(video_info)
                
                # Save to manifest
                save_to_manifest(video_info)
                
                # Add to all videos list
                all_videos.append(video_info)
                
                # Small delay to avoid rate limiting
                time.sleep(2)
        else:
            print("No videos found")
        
        # Delay between searches
        time.sleep(3)
    
    # Summary
    print(f"\n📊 Summary:")
    print(f"Total videos processed: {len(all_videos)}")
    successful = len([v for v in all_videos if v.get('download_status') == 'success'])
    print(f"Successfully downloaded: {successful}")
    print(f"Failed downloads: {len(all_videos) - successful}")
    print(f"Manifest saved to: {MANIFEST_FILE}")


if __name__ == '__main__':
    main()
