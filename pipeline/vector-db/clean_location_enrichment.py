import os
import sys

# Add the project root to the system path to ensure correct module resolution
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.clients import get_db

def clean_location_enrichment():
    """
    Removes the 'location_enrichment' section from documents that don't have
    both 'google_place_id' and 'kakao_place_id' under 'location_enrichment'.
    """
    try:
        db = get_db()
        print("Successfully connected to MongoDB.")
    except Exception as e:
        print(f"Failed to connect to MongoDB: {e}")
        return

    collection = db.places
    
    # Find documents that have location_enrichment but don't have both required fields
    # Using $or to check for missing fields
    query = {
        "location_enrichment": {"$exists": True},
        "$or": [
            {"location_enrichment.google_place_id": {"$exists": False}},
            {"location_enrichment.kakao_place_id": {"$exists": False}}
        ]
    }
    
    try:
        # Count documents to be updated
        count = collection.count_documents(query)
        print(f"Found {count} documents with incomplete location_enrichment data.")
        
        if count == 0:
            print("No documents to clean.")
            return
        
        # Remove the location_enrichment field
        result = collection.update_many(
            query,
            {"$unset": {"location_enrichment": ""}}
        )
        
        print(f"Successfully removed 'location_enrichment' from {result.modified_count} documents.")
        
    except Exception as e:
        print(f"An error occurred during the update operation: {e}")

if __name__ == "__main__":
    clean_location_enrichment()

