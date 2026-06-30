"""
MongoDB ORM Models for Travel Buddy Analysis Data

This module defines SQLAlchemy models for MongoDB collections that store
video analysis data from the Gemini analyzer.
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from sqlalchemy import (
    Column, String, Integer, Boolean, DateTime, Text, 
    Float, JSON, Index, create_engine
)
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from sqlalchemy.dialects.mysql import LONGTEXT
import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Base = declarative_base() # This line is not needed with pymongo

class LocationInfo: # No longer a SQLAlchemy model
    """Embedded document for location information"""
    __tablename__ = "location_info"
    
    id = Column(String(255), primary_key=True)
    location_type = Column(String(100), nullable=False)
    location = Column(Text, nullable=False)

class Place: # No longer a SQLAlchemy model
    """Model for individual places/activities found in videos"""
    __tablename__ = "places"
    
    # Primary key
    id = Column(String(255), primary_key=True)  # Auto-generated ObjectId
    
    # Source video information
    source_video_id = Column(String(255), nullable=False, index=True)
    source_video_title = Column(Text)
    source_video_description = Column(Text)
    source_channel_title = Column(String(255))
    
    # Analysis metadata
    analysis_timestamp = Column(DateTime, default=datetime.utcnow)
    is_korea = Column(Boolean, nullable=False, default=True)
    is_relevant = Column(Boolean, nullable=False, default=True)
    is_liked = Column(Boolean, default=False)
    
    # Place categorization
    category = Column(String(100), nullable=False, index=True)
    food_type = Column(String(255))
    main_subject = Column(Text, nullable=False)
    detailed_description = Column(Text, nullable=False)
    
    # Activity details
    actions = Column(JSON)  # List of strings
    setting = Column(Text)
    key_objects = Column(JSON)  # List of strings
    mood = Column(String(100))
    group_size = Column(Integer)
    
    # Location information (embedded document)
    location_type = Column(String(100))
    location = Column(Text)
    
    # Content analysis
    transcript = Column(Text)
    transcript_en = Column(Text)
    ocr_text = Column(Text)
    relevant_caption = Column(Boolean, default=True)
    
    # Practical information
    estimated_cost = Column(String(50))
    recommended_time = Column(String(100))
    accessibility = Column(Text)
    local_insights = Column(Text)
    grounded_knowledge = Column(Text)
    
    # External links
    google_maps_link = Column(Text)
    website = Column(Text)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Indexes for better query performance
    __table_args__ = (
        Index('idx_source_video_id', 'source_video_id'),
        Index('idx_category', 'category'),
        Index('idx_is_korea', 'is_korea'),
        Index('idx_is_relevant', 'is_relevant'),
        Index('idx_location_type', 'location_type'),
        Index('idx_created_at', 'created_at'),
        Index('idx_analysis_timestamp', 'analysis_timestamp'),
    )

class VideoAnalysis: # No longer a SQLAlchemy model
    """Model for video analysis metadata and results"""
    __tablename__ = "video_analyses"
    
    # Primary key
    video_id = Column(String(255), primary_key=True)
    
    # Video metadata
    video_title = Column(Text, nullable=False)
    video_description = Column(Text)
    channel_title = Column(String(255))
    
    # Analysis metadata
    analysis_timestamp = Column(DateTime, default=datetime.utcnow)
    success = Column(Boolean, nullable=False, default=False)
    places_count = Column(Integer, default=0)
    error_message = Column(Text)
    
    # Video statistics
    duration = Column(Integer)  # Duration in seconds
    view_count = Column(Integer)
    like_count = Column(Integer)
    comment_count = Column(Integer)
    
    # Storage information
    gcs_path = Column(Text)
    url = Column(Text)
    published_at = Column(DateTime)
    
    # Processing metadata
    source = Column(String(100), default="youtube_manifest")
    processed_at = Column(DateTime, default=datetime.utcnow)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Indexes
    __table_args__ = (
        Index('idx_channel_title', 'channel_title'),
        Index('idx_success', 'success'),
        Index('idx_analysis_timestamp', 'analysis_timestamp'),
        Index('idx_processed_at', 'processed_at'),
        Index('idx_source', 'source'),
    )

class User: # No longer a SQLAlchemy model
    """Model for user accounts and preferences"""
    __tablename__ = "users"
    
    # Primary key
    id = Column(String(255), primary_key=True)
    
    # User information
    username = Column(String(100), unique=True, nullable=False, index=True)
    email = Column(String(255), unique=True, nullable=False, index=True)
    display_name = Column(String(255))
    
    # Preferences
    preferred_categories = Column(JSON)  # List of preferred categories
    preferred_locations = Column(JSON)  # List of preferred locations
    
    # Account status
    is_active = Column(Boolean, default=True)
    is_verified = Column(Boolean, default=False)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    last_login = Column(DateTime)
    
    # Indexes
    __table_args__ = (
        Index('idx_username', 'username'),
        Index('idx_email', 'email'),
        Index('idx_is_active', 'is_active'),
    )

class Bookmark: # No longer a SQLAlchemy model
    """Model for user bookmarks"""
    __tablename__ = "bookmarks"
    
    # Primary key
    id = Column(String(255), primary_key=True)
    
    # References
    user_id = Column(String(255), nullable=False, index=True)
    place_id = Column(String(255), nullable=False, index=True)
    
    # Bookmark metadata
    notes = Column(Text)
    tags = Column(JSON)  # List of tags
    priority = Column(Integer, default=1)  # 1-5 priority scale
    
    # Status
    is_visited = Column(Boolean, default=False)
    visited_at = Column(DateTime)
    
    # Timestamps
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    # Indexes
    __table_args__ = (
        Index('idx_user_id', 'user_id'),
        Index('idx_place_id', 'place_id'),
        Index('idx_user_place', 'user_id', 'place_id'),
        Index('idx_created_at', 'created_at'),
        Index('idx_is_visited', 'is_visited'),
    )

# The DatabaseConfig class, init_database, get_database, get_client, and close_database functions
# are no longer needed here as client management is centralized in common/clients.py.
# They can be entirely removed from this file.

# Repository pattern for data access
class PlaceRepository:
    """Repository for Place operations"""
    
    def __init__(self, db, collection_name: str = "places"): # Expect a db instance to be passed in
        if db is None:
            raise ValueError("A database instance must be provided.")
        self.db = db
        self.collection = self.db[collection_name]
    
    def create(self, place_data: Dict[str, Any]) -> str:
        """Create a new place"""
        result = self.collection.insert_one(place_data)
        return str(result.inserted_id)
    
    def create_many(self, places_data: List[Dict[str, Any]]) -> List[str]:
        """Create multiple places"""
        result = self.collection.insert_many(places_data)
        return [str(id) for id in result.inserted_ids]
    
    def find_by_video_id(self, video_id: str) -> List[Dict[str, Any]]:
        """Find all places for a specific video"""
        return list(self.collection.find({"source_video_id": video_id}))
    
    def find_by_category(self, category: str) -> List[Dict[str, Any]]:
        """Find places by category"""
        return list(self.collection.find({"category": category}))
    
    def find_relevant_korean_places(self) -> List[Dict[str, Any]]:
        """Find all relevant Korean places"""
        return list(self.collection.find({
            "is_korea": True,
            "is_relevant": True
        }))
    
    def update_like_status(self, place_id: str, is_liked: bool) -> bool:
        """Update like status for a place"""
        result = self.collection.update_one(
            {"_id": place_id},
            {"$set": {"is_liked": is_liked}}
        )
        return result.modified_count > 0
    
    def delete_by_video_id(self, video_id: str) -> int:
        """Delete all places for a specific video"""
        result = self.collection.delete_many({"source_video_id": video_id})
        return result.deleted_count

class VideoAnalysisRepository:
    """Repository for VideoAnalysis operations"""
    
    def __init__(self, db, collection_name: str = "video_analyses"): # Expect a db instance to be passed in
        if db is None:
            raise ValueError("A database instance must be provided.")
        self.db = db
        self.collection = self.db[collection_name]
    
    def create(self, analysis_data: Dict[str, Any]) -> str:
        """Create a new video analysis"""
        result = self.collection.insert_one(analysis_data)
        return str(result.inserted_id)
    
    def find_by_video_id(self, video_id: str) -> Optional[Dict[str, Any]]:
        """Find analysis by video ID"""
        return self.collection.find_one({"video_id": video_id})
    
    def find_successful_analyses(self) -> List[Dict[str, Any]]:
        """Find all successful analyses"""
        return list(self.collection.find({"success": True}))
    
    def update_analysis(self, video_id: str, update_data: Dict[str, Any]) -> bool:
        """Update analysis data"""
        result = self.collection.update_one(
            {"video_id": video_id},
            {"$set": update_data}
        )
        return result.modified_count > 0
    
    def delete_by_video_id(self, video_id: str) -> bool:
        """Delete analysis by video ID"""
        result = self.collection.delete_one({"video_id": video_id})
        return result.deleted_count > 0

# Utility functions for data conversion
def convert_analysis_result_to_place(analysis_item: Dict[str, Any], video_data: Dict[str, Any]) -> Dict[str, Any]:
    """Convert analysis result item to place document"""
    place_data = {
        "source_video_id": video_data["video_id"],
        "source_video_title": video_data.get("title", ""),
        "source_video_description": video_data.get("description", ""),
        "source_channel_title": video_data.get("channel_title", ""),
        "analysis_timestamp": datetime.utcnow(),
        "is_korea": analysis_item.get("is_korea", True),
        "is_relevant": analysis_item.get("is_relevant", True),
        "is_liked": False,  # Default value
        "category": analysis_item.get("category", ""),
        "food_type": analysis_item.get("food_type", ""),
        "main_subject": analysis_item.get("main_subject", ""),
        "detailed_description": analysis_item.get("detailed_description", ""),
        "actions": analysis_item.get("actions", []),
        "setting": analysis_item.get("setting", ""),
        "key_objects": analysis_item.get("key_objects", []),
        "mood": analysis_item.get("mood", ""),
        "group_size": analysis_item.get("group_size", -1),
        "location_type": analysis_item.get("location", {}).get("location_type", ""),
        "location": analysis_item.get("location", {}).get("location", ""),
        "transcript": analysis_item.get("transcript", ""),
        "transcript_en": analysis_item.get("transcript_en", ""),
        "ocr_text": analysis_item.get("ocr_text", ""),
        "relevant_caption": analysis_item.get("relevant_caption", True),
        "estimated_cost": analysis_item.get("estimated_cost", ""),
        "recommended_time": analysis_item.get("recommended_time", ""),
        "accessibility": analysis_item.get("accessibility", ""),
        "local_insights": analysis_item.get("local_insights", ""),
        "grounded_knowledge": analysis_item.get("grounded_knowledge", ""),
        "google_maps_link": analysis_item.get("google_maps_link", ""),
        "website": analysis_item.get("website", ""),
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    return place_data

def convert_video_data_to_analysis(video_data: Dict[str, Any], analysis_result: List[Dict[str, Any]], success: bool) -> Dict[str, Any]:
    """Convert video data to analysis document"""
    analysis_data = {
        "video_id": video_data["video_id"],
        "video_title": video_data.get("title", ""),
        "video_description": video_data.get("description", ""),
        "channel_title": video_data.get("channel_title", ""),
        "analysis_timestamp": datetime.utcnow(),
        "success": success,
        "places_count": len(analysis_result) if analysis_result and isinstance(analysis_result, list) else 0,
        "error_message": None if success else "Analysis failed",
        "duration": video_data.get("duration", 0),
        "view_count": video_data.get("view_count", 0),
        "like_count": video_data.get("like_count", 0),
        "comment_count": video_data.get("comment_count", 0),
        "gcs_path": video_data.get("gcs_path", ""),
        "url": video_data.get("url", ""),
        "published_at": video_data.get("published_at"),
        "source": "youtube_manifest",
        "processed_at": datetime.utcnow(),
        "created_at": datetime.utcnow(),
        "updated_at": datetime.utcnow()
    }
    return analysis_data
