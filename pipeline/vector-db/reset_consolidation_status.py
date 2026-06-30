import os
import sys

# Add the project root to the system path to ensure correct module resolution
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from common.clients import get_db

def reset_consolidation_status():
    """
    Connects to MongoDB and resets the 'consolidated' status for all relevant documents.
    """
    try:
        db = get_db()
        print("Successfully connected to MongoDB.")
    except Exception as e:
        print(f"Failed to connect to MongoDB: {e}")
        return

    collection = db.places
    query = {"consolidated": True}
    update = {"$set": {"consolidated": False}}

    try:
        print("Finding documents with 'consolidated: true' and setting to false...")
        result = collection.update_many(query, update)
        print(f"Successfully updated {result.modified_count} documents.")
        
        # Optional: Print the number of documents that now have consolidated: false
        count_false = collection.count_documents({"consolidated": False})
        print(f"Total documents now marked for processing: {count_false}")

    except Exception as e:
        print(f"An error occurred during the update operation: {e}")

if __name__ == "__main__":
    reset_consolidation_status()
