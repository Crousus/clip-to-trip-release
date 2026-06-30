import os
import sys
import json
import time
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Union

# Add the project root to the system path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from common import config_loader
from common.clients import get_db, get_storage, initialize_vertexai

import vertexai
from vertexai.generative_models import GenerativeModel, Part, GenerationConfig, SafetySetting, HarmCategory, HarmBlockThreshold

# Import MongoDB ORM models
from models import (
    PlaceRepository, VideoAnalysisRepository,
    convert_analysis_result_to_place, convert_video_data_to_analysis
)
from prompts import get_formatted_prompt

# =============================================================================
# CONFIGURATION OPTIONS - MODIFY THESE AS NEEDED
# =============================================================================

# GCS Configuration
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME", "your-gcs-bucket-name")

# Processing Configuration
MAX_VIDEOS_TO_PROCESS = 1000  # Set to None to process all videos
PROCESSING_DELAY = 0.5  # Delay between video processing (seconds)
SKIP_ALREADY_PROCESSED = True  # Skip videos that already have analysis results
ENABLE_MONGODB = True  # Set to False to disable MongoDB operations (manifest-only mode)

# Parallel Processing Configuration
MAX_CONCURRENT_REQUESTS = 5  # Maximum number of concurrent Gemini API requests

# Token tracking
total_tokens_used = 0

# Global set to track videos currently being processed (thread-safe)
processing_videos = set()

# Gemini Configuration
GEMINI_MODEL_NAME = "gemini-2.5-pro"
GEMINI_TEMPERATURE = 0.2
GEMINI_TOP_P = 0.95
GEMINI_TOP_K = 40

# =============================================================================
# END CONFIGURATION
# =============================================================================

class Analyzer:
    """A class to encapsulate the video analysis logic for a specific country."""

    def __init__(self, config: dict):
        """Initialize the Analyzer with a country-specific configuration."""
        self.config = config
        self.country_name = config["country_name"]
        
        # Paths
        self.video_manifest_path = config["video_manifest_path"]
        self.analysis_manifest_path = config["analysis_manifest_path"]
        self.analysis_manifest_backup_path = f"{self.analysis_manifest_path.split('.')[0]}_backup.json"
        self.gcs_video_folder = config["gcs_video_folder"]

        # Clients
        try:
            initialize_vertexai()
            self.storage_client = get_storage()
            self.mongodb_db = get_db()
            
            self.place_repo = PlaceRepository(self.mongodb_db, collection_name=config["mongodb_collection_places"])
            self.video_analysis_repo = VideoAnalysisRepository(self.mongodb_db, collection_name=config["mongodb_collection_video_analyses"])
            
            self.gemini_model = GenerativeModel(GEMINI_MODEL_NAME)
            
            print(f"[{self.country_name}] All clients initialized successfully.")
        except Exception as e:
            print(f"[{self.country_name}] FATAL: Client initialization failed: {e}")
            exit(1)

    def load_video_manifest(self):
        """Load the video manifest JSON file."""
        try:
            with open(self.video_manifest_path, 'r', encoding='utf-8') as f:
                manifest = json.load(f)
            print(f"[{self.country_name}] Loaded video manifest with {len(manifest)} videos")
            return manifest
        except Exception as e:
            print(f"[{self.country_name}] Error loading video manifest: {e}")
            return None

    def load_analysis_manifest(self):
        """Load the analysis manifest JSON file."""
        try:
            if os.path.exists(self.analysis_manifest_path):
                with open(self.analysis_manifest_path, 'r', encoding='utf-8') as f:
                    manifest = json.load(f)
                print(f"[{self.country_name}] Loaded analysis manifest with {len(manifest)} entries")
                return manifest
            else:
                print(f"[{self.country_name}] Analysis manifest not found, starting with empty manifest")
                return []
        except Exception as e:
            print(f"[{self.country_name}] Error loading analysis manifest: {e}")
            return []

    def save_analysis_manifest(self, analysis_manifest):
        """Save the analysis manifest to file with backup."""
        try:
            if os.path.exists(self.analysis_manifest_path):
                import shutil
                shutil.copy2(self.analysis_manifest_path, self.analysis_manifest_backup_path)
                print(f"[{self.country_name}] Created backup: {self.analysis_manifest_backup_path}")
            
            manifest_dir = os.path.dirname(self.analysis_manifest_path)
            if manifest_dir:
                os.makedirs(manifest_dir, exist_ok=True)
            
            with open(self.analysis_manifest_path, 'w', encoding='utf-8') as f:
                json.dump(analysis_manifest, f, indent=2, ensure_ascii=False)
            print(f"[{self.country_name}] Saved analysis manifest with {len(analysis_manifest)} entries")
            return True
        except Exception as e:
            print(f"[{self.country_name}] Error saving analysis manifest: {e}")
            return False

    def add_analysis_to_manifest(self, analysis_manifest, video_id, video_data, analysis_result, success):
        """Add analysis result to the manifest."""
        analysis_entry = {
            "video_id": video_id,
            "video_title": video_data.get("title", ""),
            "video_description": video_data.get("description", ""),
            "channel_title": video_data.get("channel_title", ""),
            "analysis_timestamp": datetime.now().isoformat(timespec='microseconds'),
            "success": success,
            "places_count": len(analysis_result) if analysis_result and isinstance(analysis_result, list) else 0,
            "analysis_result": analysis_result if success else None,
            "error_message": None if success else "Analysis failed",
            "gcs_path": video_data.get("gcs_path", ""),
            "duration": video_data.get("duration", 0),
            "view_count": video_data.get("view_count", 0),
            "like_count": video_data.get("like_count", 0)
        }
        
        existing_index = next((i for i, entry in enumerate(analysis_manifest) if entry.get("video_id") == video_id), None)
        
        if existing_index is not None:
            analysis_manifest[existing_index] = analysis_entry
            print(f"[{self.country_name}] Updated analysis entry for video {video_id}")
        else:
            analysis_manifest.append(analysis_entry)
            print(f"[{self.country_name}] Added new analysis entry for video {video_id}")
        
        return analysis_manifest

    def check_video_already_processed(self, video_id, analysis_manifest=None):
        """Check if a video has already been processed."""
        if analysis_manifest:
            if any(entry.get("video_id") == video_id and entry.get("success") for entry in analysis_manifest):
                print(f"[{self.country_name}] Video {video_id} found in analysis manifest as successfully processed")
                return True
        
        if ENABLE_MONGODB and self.video_analysis_repo:
            try:
                existing_analysis = self.video_analysis_repo.find_by_video_id(video_id)
                if existing_analysis and existing_analysis.get("success"):
                    print(f"[{self.country_name}] Video {video_id} found in MongoDB as already processed")
                    return True
            except Exception as e:
                print(f"[{self.country_name}] Error checking MongoDB for video {video_id}: {e}")
        
        return False

    def process_single_video(self, video_data):
        """Process a single video."""
        video_id = video_data["video_id"]
        
        if video_id in processing_videos:
            print(f"[{self.country_name}] ⏭️ Video {video_id} is already being processed. Skipping.")
            return {"video_id": video_id, "success": False, "skipped": True, "analysis": None, "places_count": 0, "errors": []}
        
        if SKIP_ALREADY_PROCESSED and self.check_video_already_processed(video_id, None):
            print(f"[{self.country_name}] ⏭️ Video {video_id} already processed. Skipping.")
            return {"video_id": video_id, "success": False, "skipped": True, "analysis": None, "places_count": 0, "errors": []}

        processing_videos.add(video_id)
        print(f"[{self.country_name}] 🔒 Video {video_id} marked for processing.")

        try:
            print(f"[{self.country_name}] 🔄 Starting processing of video: {video_id}")
            title = video_data.get("title", "")
            description = video_data.get("description", "")
            channel_title = video_data.get("channel_title", "")
            
            analysis, success, places_count, errors = None, False, 0, []
            
            try:
                analysis = self.process_video_with_gemini(
                    video_id,
                    title,
                    description,
                    channel_title,
                    video_data.get("gcs_path")
                )
                if analysis:
                    created_places_count, place_errors = self.create_place_documents(analysis, video_id, video_data)
                    places_count = created_places_count
                    errors.extend(place_errors)
                    
                    if not place_errors:
                        self.store_video_metadata(video_data, analysis, True)
                        print(f"[{self.country_name}] ✅ Successfully processed video {video_id}, created {created_places_count} places.")
                        success = True
                    else:
                        print(f"[{self.country_name}] ❌ Error creating places for video {video_id}.")
                        self.store_video_metadata(video_data, analysis, False)
                else:
                    print(f"[{self.country_name}] ❌ Gemini analysis failed for video {video_id}.")
                    self.store_video_metadata(video_data, None, False)
                    errors.append("Gemini analysis failed")

            except Exception as e:
                error_msg = f"Critical error processing video {video_id}: {str(e)}"
                print(f"[{self.country_name}] ❌ {error_msg}")
                self.store_video_metadata(video_data, None, False)
                errors.append(error_msg)

            return {
                "video_id": video_id, "success": success, "skipped": False,
                "analysis": analysis, "places_count": places_count, "errors": errors,
                "video_data": video_data
            }
        finally:
            processing_videos.discard(video_id)
            print(f"[{self.country_name}] 🔓 Video {video_id} processing complete.")

    def process_video_with_gemini(self, video_id, title, description, channel_title, gcs_path=None):
        """Process a video using the Gemini API."""
        global total_tokens_used
        try:
            video_url = (gcs_path or f"gs://{GCS_BUCKET_NAME}/{self.gcs_video_folder}/{video_id}.mp4").strip()

            if not video_url:
                raise ValueError("No GCS path available for video")

            if not video_url.startswith("gs://"):
                video_url = f"gs://{GCS_BUCKET_NAME}/{video_url.lstrip('/')}"

            print(f"[{self.country_name}] Using video URL: {video_url}")
            video_part = Part.from_uri(uri=video_url, mime_type="video/mp4")

            prompt = get_formatted_prompt(self.country_name, title, description, channel_title)

            generation_config = GenerationConfig(
                response_mime_type="application/json",
                temperature=GEMINI_TEMPERATURE, 
                top_p=GEMINI_TOP_P, 
                top_k=GEMINI_TOP_K,
                max_output_tokens=65536,
            )
            safety_settings = {
                category: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE for category in
                [HarmCategory.HARM_CATEGORY_HARASSMENT, HarmCategory.HARM_CATEGORY_HATE_SPEECH,
                 HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT, HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT]
            }

            response = self.gemini_model.generate_content(
                contents=[video_part, prompt],
                generation_config=generation_config, safety_settings=safety_settings
            )

            if hasattr(response, 'usage_metadata') and response.usage_metadata:
                tokens_used = response.usage_metadata.total_token_count
                total_tokens_used += tokens_used
                print(f"[{self.country_name}] 📊 Tokens used for video {video_id}: {tokens_used}")

            if hasattr(response, 'text') and response.text:
                cleaned_response = response.text.strip().removeprefix("```json").removesuffix("```").strip()
                return json.loads(cleaned_response)
            
            print(f"[{self.country_name}] Error: Gemini response did not contain text. Response: {response}")
            return None

        except json.JSONDecodeError as json_error:
            print(f"[{self.country_name}] JSONDecodeError: {str(json_error)}. Response: {getattr(response, 'text', 'No text')}")
            return None
        except Exception as e:
            print(f"[{self.country_name}] Error processing video with Gemini: {str(e)}")
            import traceback
            print(traceback.format_exc())
            return None

    def create_place_documents(self, places_data, source_video_id, source_video_data):
        """Create documents in the places collection."""
        if not ENABLE_MONGODB or not self.place_repo:
            print(f"[{self.country_name}] MongoDB disabled, skipping place creation for video {source_video_id}")
            return len(places_data) if isinstance(places_data, list) else 0, []
        
        created_count, errors = 0, []
        if not isinstance(places_data, list):
            errors.append("Invalid format for places data (not a list)")
            return 0, errors

        for i, place in enumerate(places_data):
            try:
                place_doc = convert_analysis_result_to_place(place, source_video_data)
                place_id = self.place_repo.create(place_doc)
                created_count += 1
                print(f"[{self.country_name}] Created place {i+1} for video {source_video_id} with ID: {place_id}")
            except Exception as e:
                errors.append(f"Error creating place {i+1} for video {source_video_id}: {str(e)}")
        
        return created_count, errors

    def store_video_metadata(self, video_data, analysis_result, success):
        """Store video metadata in MongoDB."""
        if not ENABLE_MONGODB or not self.video_analysis_repo:
            return True

        try:
            analysis_doc = convert_video_data_to_analysis(video_data, analysis_result, success)
            self.video_analysis_repo.create(analysis_doc)
            return True
        except Exception as e:
            print(f"[{self.country_name}] Error storing video metadata for {video_data['video_id']}: {e}")
            return False

    def run(self):
        """Main function to run the analysis for the configured country."""
        print(f"🚀 Starting video analysis for {self.country_name}...")
        
        manifest = self.load_video_manifest()
        if not manifest:
            return
        
        analysis_manifest = self.load_analysis_manifest()
        
        eligible_videos = [
            v for v in manifest if v.get("processing_status") == "success" and v.get("gcs_upload_status") == "success" and v.get("gcs_path")
        ]
        
        print(f"[{self.country_name}] 📋 Found {len(eligible_videos)} eligible videos.")
        if not eligible_videos:
            return

        if MAX_VIDEOS_TO_PROCESS:
            eligible_videos = eligible_videos[:MAX_VIDEOS_TO_PROCESS]
        
        start_time = time.time()
        
        results = []
        for video in eligible_videos:
            try:
                result = self.process_single_video(video)
                results.append(result)
            except Exception as e:
                print(f"[{self.country_name}] ❌ Unhandled exception for video {video.get('video_id', 'N/A')}: {e}")
                import traceback
                traceback.print_exc()
                results.append(e)

        processing_time = time.time() - start_time
        
        processed_count, success_count, error_count, skipped_count, total_places_created = 0, 0, 0, 0, 0
        
        for result in results:
            if isinstance(result, Exception):
                error_count += 1
                continue
            
            if result["skipped"]:
                skipped_count += 1
            else:
                processed_count += 1
                if result["success"]:
                    success_count += 1
                    total_places_created += result["places_count"]
                else:
                    error_count += 1
                
                analysis_manifest = self.add_analysis_to_manifest(
                    analysis_manifest, result["video_id"], result["video_data"],
                    result["analysis"], result["success"]
                )
        
        self.save_analysis_manifest(analysis_manifest)
        
        print(f"\n=== [{self.country_name}] Processing Summary ===")
        print(f"⏱️ Total time: {processing_time:.2f}s")
        print(f"📊 Processed: {processed_count}, Successful: {success_count}, Errors: {error_count}, Skipped: {skipped_count}")
        print(f"🏢 Total places created: {total_places_created}")
        print(f"💰 Total tokens used: {total_tokens_used}")
        
        # The database client is managed centrally, so we don't close it here.
        # if ENABLE_MONGODB:
        #     close_database()
        #     print(f"[{self.country_name}] 🔌 MongoDB connection closed")
