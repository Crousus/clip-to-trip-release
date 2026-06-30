import os
import sys
import json
from typing import List
from bson import ObjectId

# Add the project root to the system path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from common.clients import get_db
from chromadb_client import ChromaDBClient
from pinecone_client import PineconeClient
from embedding_generator import EmbeddingGenerator
import utils

# --- Configuration ---
BATCH_SIZE = int(os.getenv("BATCH_SIZE", 50))

def get_unprocessed_places(db, batch_size: int) -> List[dict]:
    """Fetches a batch of unprocessed places from MongoDB."""
    query = {
        "is_korea": True,
        "is_relevant": True,
        "consolidated": {"$ne": True}
    }
    return list(db.places.find(query).limit(batch_size))

def mark_as_consolidated(db, document_ids: List[ObjectId]):
    """Marks a list of documents as consolidated."""
    db.places.update_many(
        {"_id": {"$in": document_ids}},
        {"$set": {"consolidated": True}}
    )

class ConsolidationService:
    def __init__(self):
        self.db = get_db()
        
        vector_db_client_type = os.getenv("VECTOR_DB_CLIENT", "chroma").lower()
        if vector_db_client_type == "pinecone":
            self.vector_db_client = PineconeClient()
            print("Using Pinecone as vector database client.")
        else:
            self.vector_db_client = ChromaDBClient()
            print("Using ChromaDB as vector database client.")

        self.embed_generator = EmbeddingGenerator()
        self.consolidated_places = {} # In-memory store for the current batch

    def process_batch(self):
        """
        Processes a batch of unprocessed documents from MongoDB.
        """
        unprocessed_places = get_unprocessed_places(self.db, BATCH_SIZE)

        print(f"Unprocessed places: {unprocessed_places}")
        
        if not unprocessed_places:
            print("No new places to process.")
            return

        print(f"Found {len(unprocessed_places)} places to process.")
        
        processed_ids = []

        for place in unprocessed_places:
            self._process_place(place)
            processed_ids.append(place['_id'])

        self._finalize_batch()
        
        # Mark processed documents as consolidated in MongoDB
        if processed_ids:
            mark_as_consolidated(self.db, processed_ids)
            print(f"Marked {len(processed_ids)} places as consolidated.")

    def _process_place(self, place):
        """
        Processes a single place document.
        """
        location_key = utils.get_location_key(place)
        if not location_key[1]:
            print(f"Skipping place {place['_id']} due to missing location key.")
            return

        matched_place_id = self._find_match(location_key)

        if matched_place_id:
            # Merge with existing consolidated place
            self.consolidated_places[matched_place_id] = utils.merge_place_into_consolidated(
                self.consolidated_places[matched_place_id], place
            )
        else:
            # Create a new consolidated place
            new_place = utils.create_consolidated_place(place)
            self.consolidated_places[new_place['id']] = new_place

    def _find_match(self, location_key):
        """
        Finds a matching consolidated place in the current batch.
        """
        for place_id, consolidated_place in self.consolidated_places.items():
            existing_loc_key = utils.get_location_key(consolidated_place)
            if utils.is_similar_location(location_key, existing_loc_key):
                return place_id
        return None

    def _finalize_batch(self):
        """
        Generates embeddings and upserts the consolidated places to ChromaDB.
        """
        places_to_upsert = []
        vector_db_client_type = os.getenv("VECTOR_DB_CLIENT", "chroma").lower()

        for place_id, place_data in self.consolidated_places.items():
            descriptive_text = utils.generate_descriptive_text(place_data)
            
            place_for_upsert = {
                'id': place_id,
                'document': descriptive_text,
                'metadata': {
                    k: json.dumps(v, default=str) if isinstance(v, (dict, list)) else v 
                    for k, v in place_data.items() 
                    if k not in ['id', 'embedding', 'document'] and v is not None
                }
            }

            if vector_db_client_type == "pinecone":
                # Pinecone with integrated embeddings handles embedding generation.
                # No embedding is generated here.
                pass
            else:
                # For ChromaDB or other clients, generate embedding.
                embedding = self.embed_generator.generate_embedding(descriptive_text, place_data)
                if embedding:
                    place_for_upsert['embedding'] = embedding
                else:
                    # Don't upsert if embedding generation failed
                    continue

            places_to_upsert.append(place_for_upsert)

        if places_to_upsert:
            self.vector_db_client.upsert_places(places_to_upsert)
        
        # Clear the in-memory store for the next batch
        self.consolidated_places = {}

    def shutdown(self):
        # Centralized client management handles connection closing
        print("Consolidation service shut down.")
