import os
import sys
import time
import argparse
from typing import List, Dict, Any
from bson import ObjectId
import dotenv

# Add the project root to the system path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from common.clients import get_db
from enrichment_agent import EnrichmentAgent
from config import get_country_config

# --- Configuration ---
BATCH_SIZE = int(os.getenv("BATCH_SIZE", 10))
PROCESSING_DELAY_SECONDS = int(os.getenv("PROCESSING_DELAY_SECONDS", 60))

dotenv.load_dotenv(dotenv_path='./.env')

def get_unprocessed_places(db, collection_name: str, batch_size: int) -> List[Dict[str, Any]]:
    """Fetches a batch of unprocessed places from a specific collection."""
    query = {
        "is_relevant": True,
        "location_enrichment": {"$exists": False}
    }
    try:
        collection = db[collection_name]
        return list(collection.find(query).limit(batch_size))
    except Exception as e:
        print(f"❌ Error fetching unprocessed places from '{collection_name}': {e}")
        return []

def update_place_with_enrichment(db, collection_name: str, place_id: ObjectId, enrichment_data: Dict[str, Any]):
    """Updates a place document in a specific collection with enriched location data."""
    update_query = {"$set": {"location_enrichment": enrichment_data}}
    try:
        collection = db[collection_name]
        result = collection.update_one({"_id": place_id}, update_query)
        if result.modified_count > 0:
            print(f"✅ Successfully updated place {place_id} in '{collection_name}'.")
        else:
            print(f"⚠️ Could not find place {place_id} in '{collection_name}' to update.")
    except Exception as e:
        print(f"❌ Error updating place {place_id} in '{collection_name}': {e}")

def main_loop(country_code: str):
    """
    The main processing loop for the enrichment agent for a specific country.
    """
    print(f"🚀 Starting Local Geospatial Enrichment Agent for {country_code.upper()}...")
    
    try:
        country_config = get_country_config(country_code)
        db = get_db()
        agent = EnrichmentAgent(country_config)
        collection_name = country_config['collection_places']
    except Exception as e:
        print(f"❌ Critical error during initialization: {e}")
        sys.exit(1)

    try:
        while True:
            print("\n" + "="*50)
            print(f"Looking for new places to process in collection '{collection_name}'...")
            
            # Fetch a batch of unprocessed documents
            unprocessed_places = get_unprocessed_places(db, collection_name, BATCH_SIZE)
            
            if not unprocessed_places:
                print(f"No unprocessed places found. Waiting for {PROCESSING_DELAY_SECONDS} seconds...")
                time.sleep(PROCESSING_DELAY_SECONDS)
                continue

            print(f"Found {len(unprocessed_places)} places to process.")
            
            # Process each document
            for place in unprocessed_places:
                # Process the place to get enrichment data
                enrichment_data = agent.process_place(place)
                
                # If enrichment is successful, update the document in MongoDB
                if enrichment_data:
                    update_place_with_enrichment(db, collection_name, place['_id'], enrichment_data)
                else:
                    # Optionally, mark the document as failed or skip for now
                    print(f"⚠️ Failed to enrich place {place['_id']}. It will be retried later.")
            
            print("\nBatch finished. Looking for more...")

    except KeyboardInterrupt:
        print("\nGracefully shutting down...")
    finally:
        # The centralized client manager handles connection closing, so no need to do it here.
        print("Agent stopped.")

# The __main__ block is removed as this script is now imported by country-specific runners.
