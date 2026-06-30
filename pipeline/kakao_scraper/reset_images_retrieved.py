import os
import sys

# Add the project root to the system path to ensure correct module resolution
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.clients import get_db

def reset_images_retrieved():
    """
    Connects to MongoDB and resets the 'images_retrieved' flag for all documents.
    This allows re-processing places to retrieve images again.
    """
    try:
        db = get_db()
        print("Successfully connected to MongoDB.")
    except Exception as e:
        print(f"Failed to connect to MongoDB: {e}")
        return

    collection = db.places
    
    # Find all documents that have images_retrieved set to True
    query = {"images_retrieved": True}
    
    try:
        # Count documents to be updated
        count = collection.count_documents(query)
        print(f"Found {count} documents with 'images_retrieved: True'.")
        
        if count == 0:
            print("No documents to reset.")
            return
        
        # Unset the images_retrieved field (this allows them to be processed again)
        result = collection.update_many(
            query,
            {"$unset": {"images_retrieved": ""}}
        )
        
        print(f"Successfully reset 'images_retrieved' flag for {result.modified_count} documents.")
        print(f"These documents can now be processed again by the kakao_scraper.")
        
    except Exception as e:
        print(f"An error occurred during the update operation: {e}")

if __name__ == "__main__":
    reset_images_retrieved()

