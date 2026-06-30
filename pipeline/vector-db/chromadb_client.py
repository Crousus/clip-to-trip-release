import os
import chromadb
from chromadb.utils import embedding_functions

class ChromaDBClient:
    def __init__(self):
        try:
            chroma_host = os.getenv("CHROMA_HOST", "localhost")
            chroma_port = os.getenv("CHROMA_PORT", "8000")
            collection_name = os.getenv("CHROMADB_COLLECTION", "travel_buddy_places")
            
            self.client = chromadb.HttpClient(host=chroma_host, port=chroma_port)
            self.collection = self.client.get_or_create_collection(
                name=collection_name,
                metadata={"hnsw:space": "cosine"} 
            )
            print("✅ ChromaDB connection successful.")
        except Exception as e:
            print(f"❌ ChromaDB connection failed: {e}")
            raise

    def upsert_places(self, places):
        """
        Upserts a list of consolidated places into ChromaDB.
        """
        if not places:
            return

        self.collection.upsert(
            ids=[place['id'] for place in places],
            embeddings=[place['embedding'] for place in places],
            documents=[place['document'] for place in places],
            metadatas=[place['metadata'] for place in places]
        )
        print(f"Upserted {len(places)} places to ChromaDB.")

    def get_place(self, place_id):
        return self.collection.get(ids=[place_id])
