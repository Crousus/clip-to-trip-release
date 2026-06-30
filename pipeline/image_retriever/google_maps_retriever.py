import os
import sys
import time
import tempfile
from typing import List, Dict, Any, Optional
from bson import ObjectId

# Add project root to path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from common.clients import get_db, get_storage, get_google_maps_client
import common.config_loader

# Config
BATCH_SIZE = int(os.getenv("BATCH_SIZE", 5))
PROCESSING_DELAY_SECONDS = int(os.getenv("PROCESSING_DELAY_SECONDS", 60))

class GoogleMapsImageRetriever:
    """
    Retrieves images for places using the Google Places API and uploads them to GCS.
    """
    def __init__(self, country_config: Dict[str, Any]):
        self.config = country_config
        self.db = get_db()
        self.storage_bucket = get_storage().bucket(os.getenv("GCS_BUCKET_NAME"))
        self.gmaps = get_google_maps_client()
        self.collection = self.db[self.config['collection_places']]
        print(f"✅ Initialized retriever for {self.config['name']}.")

    def get_unprocessed_places(self) -> List[Dict[str, Any]]:
        """Fetches places that have a Google Place ID but have not had images retrieved."""
        query = {
            "location_enrichment.google_place_id": {"$exists": True, "$ne": None, "$ne": ""},
            "images_retrieved": {"$ne": True}
        }
        return list(self.collection.find(query).limit(BATCH_SIZE))

    def upload_image_from_chunks(self, image_chunk_iterator, destination_blob_name: str) -> Optional[str]:
        """Saves image chunks to a temp file, uploads it to GCS, then deletes it."""
        temp_file_path = None
        try:
            # Create a temporary file to store the image
            with tempfile.NamedTemporaryFile(delete=False, suffix=".jpg") as temp_file:
                for chunk in image_chunk_iterator:
                    if chunk:
                        temp_file.write(chunk)
                temp_file_path = temp_file.name

            # Upload the temporary file to GCS
            blob = self.storage_bucket.blob(destination_blob_name)
            blob.upload_from_filename(temp_file_path, content_type='image/jpeg')
            
            gcs_uri = f"gs://{self.storage_bucket.name}/{destination_blob_name}"
            print(f"  > Successfully uploaded to {gcs_uri}")
            return gcs_uri
        except Exception as e:
            print(f"  > Error uploading to GCS: {e}")
            return None
        finally:
            # Ensure the temporary file is deleted after the operation
            if temp_file_path and os.path.exists(temp_file_path):
                os.remove(temp_file_path)

    def update_place_document(self, place_id: ObjectId, image_uris: List[str]):
        """Marks the place as processed and stores the GCS URIs of the images."""
        update = {
            "$set": {
                "images_retrieved": True,
                "images_gcs_uris": image_uris
            }
        }
        result = self.collection.update_one({"_id": place_id}, update)
        if result.modified_count > 0:
            print(f"✅ Successfully updated place {place_id}.")
        else:
            print(f"⚠️ Failed to update place {place_id}.")

    def process_place(self, place: Dict[str, Any]):
        """Fetches and uploads images for a single place."""
        place_id_str = str(place['_id'])
        google_place_id = place.get('location_enrichment', {}).get('google_place_id')
        
        print(f"\n🔄 Processing place: {place.get('main_subject', place_id_str)} (Google Place ID: {google_place_id})")

        if not google_place_id:
            print("  > Skipping, no google_place_id found.")
            self.update_place_document(place['_id'], [])
            return

        gcs_folder = self.config['gcs_image_folder']
        gcs_prefix = f"{gcs_folder}/{google_place_id}/"
        
        # Check for existing images in GCS
        try:
            existing_blobs = list(self.storage_bucket.list_blobs(prefix=gcs_prefix))
            if existing_blobs:
                print(f"  > Found {len(existing_blobs)} existing images in GCS. Skipping download.")
                image_uris = [f"gs://{self.storage_bucket.name}/{blob.name}" for blob in existing_blobs]
                self.update_place_document(place['_id'], image_uris)
                return
        except Exception as e:
             print(f"  > Warning: Error checking GCS for existing images: {e}")

        try:
            place_details = self.gmaps.place(place_id=google_place_id, fields=['photo'])
            photos = place_details.get('result', {}).get('photos', [])
            
            if not photos:
                print("  > No photos found for this place via API.")
                self.update_place_document(place['_id'], [])
                return

            print(f"  > Found {len(photos)} photo references. Retrieving up to 10.")
            
            image_uris = []
            gcs_folder = self.config['gcs_image_folder']

            for i, photo in enumerate(photos[:10]):
                photo_reference = photo.get('photo_reference')
                if not photo_reference:
                    continue

                try:
                    # Use the client's built-in method to get the raw image data
                    image_chunks = self.gmaps.places_photo(photo_reference=photo_reference, max_width=1600)
                    
                    # Upload to GCS
                    blob_name = f"{gcs_folder}/{google_place_id}/image_{i+1}.jpg"
                    gcs_uri = self.upload_image_from_chunks(image_chunks, blob_name)
                    if gcs_uri:
                        image_uris.append(gcs_uri)
                except Exception as e:
                    print(f"  > Error fetching photo reference {photo_reference}: {e}")

            self.update_place_document(place['_id'], image_uris)

        except Exception as e:
            print(f"❌ An error occurred while processing place {google_place_id}: {e}")

    def run(self):
        """Main loop to continuously fetch and process places."""
        try:
            while True:
                print("\n" + "="*50)
                print(f"Looking for new places to process in '{self.config['collection_places']}'...")
                
                places_to_process = self.get_unprocessed_places()
                
                if not places_to_process:
                    print(f"No unprocessed places found. Waiting for {PROCESSING_DELAY_SECONDS} seconds...")
                    time.sleep(PROCESSING_DELAY_SECONDS)
                    continue
                
                print(f"Found {len(places_to_process)} places to process.")
                for place in places_to_process:
                    self.process_place(place)
                    time.sleep(2)
                
                print("\nBatch finished.")
        except KeyboardInterrupt:
            print("\nGracefully shutting down...")
