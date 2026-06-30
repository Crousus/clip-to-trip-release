#!/usr/bin/env python3
"""
Simple migration script to transfer data from analysis_manifest.json to MongoDB
"""

import json
import os
from datetime import datetime
from dotenv import load_dotenv

# Import MongoDB ORM models
from models import (
    init_database, get_database, close_database,
    PlaceRepository, VideoAnalysisRepository,
    convert_analysis_result_to_place, convert_video_data_to_analysis
)

# Load environment variables
load_dotenv()

def load_analysis_manifest(file_path="analysis_manifest.json"):
    """Load the analysis manifest JSON file."""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            manifest = json.load(f)
        print(f"Loaded analysis manifest with {len(manifest)} entries")
        return manifest
    except Exception as e:
        print(f"Error loading analysis manifest: {e}")
        return None

def migrate_data():
    """Migrate data from analysis_manifest.json to MongoDB."""
    print("Starting data migration from analysis_manifest.json to MongoDB...")
    
    # Initialize database
    if not init_database():
        print("Failed to initialize MongoDB connection")
        return False
    
    db = get_database()
    place_repo = PlaceRepository(db)
    video_repo = VideoAnalysisRepository(db)
    
    # Load analysis manifest
    manifest = load_analysis_manifest()
    if not manifest:
        print("Failed to load analysis manifest")
        return False
    
    migrated_videos = 0
    migrated_places = 0
    errors = 0
    
    for entry in manifest:
        video_id = entry.get("video_id")
        if not video_id:
            print("Skipping entry without video_id")
            continue
        
        try:
            # Check if video analysis already exists
            existing_analysis = video_repo.find_by_video_id(video_id)
            if existing_analysis:
                print(f"Video {video_id} already exists in MongoDB, skipping...")
                continue
            
            # Create video analysis document
            video_data = {
                "video_id": video_id,
                "title": entry.get("video_title", ""),
                "description": entry.get("video_description", ""),
                "channel_title": entry.get("channel_title", ""),
                "duration": entry.get("duration", 0),
                "view_count": entry.get("view_count", 0),
                "like_count": entry.get("like_count", 0),
                "comment_count": 0,  # Not in manifest
                "gcs_path": entry.get("gcs_path", ""),
                "url": "",  # Not in manifest
                "published_at": None,  # Not in manifest
            }
            
            analysis_result = entry.get("analysis_result", [])
            success = entry.get("success", False)
            
            # Store video analysis
            analysis_doc = convert_video_data_to_analysis(video_data, analysis_result, success)
            analysis_doc["analysis_timestamp"] = datetime.fromisoformat(entry.get("analysis_timestamp", datetime.utcnow().isoformat()))
            
            video_repo.create(analysis_doc)
            migrated_videos += 1
            print(f"Migrated video analysis: {video_id}")
            
            # Migrate places if analysis was successful
            if success and analysis_result and isinstance(analysis_result, list):
                for place_data in analysis_result:
                    if isinstance(place_data, dict):
                        place_doc = convert_analysis_result_to_place(place_data, video_data)
                        place_doc["analysis_timestamp"] = datetime.fromisoformat(entry.get("analysis_timestamp", datetime.utcnow().isoformat()))
                        
                        place_repo.create(place_doc)
                        migrated_places += 1
                
                print(f"Migrated {len(analysis_result)} places for video: {video_id}")
            
        except Exception as e:
            print(f"Error migrating video {video_id}: {e}")
            errors += 1
    
    # Close database connection
    close_database()
    
    print(f"\n=== Migration Summary ===")
    print(f"Total entries in manifest: {len(manifest)}")
    print(f"Migrated videos: {migrated_videos}")
    print(f"Migrated places: {migrated_places}")
    print(f"Errors: {errors}")
    print("Migration completed!")

if __name__ == "__main__":
    migrate_data()
