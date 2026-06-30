import os
from pinecone import Pinecone

class PineconeClient:
    def __init__(self):
        try:
            api_key = os.getenv("PINECONE_API_KEY")
            if not api_key:
                raise ValueError("PINECONE_API_KEY environment variable not set")

            self.client = Pinecone(api_key=api_key)
            
            self.index_name = os.getenv("PINECONE_INDEX_NAME", "travel-buddy-places")
            
            if self.index_name not in self.client.list_indexes().names():
                # This is a fallback for development. 
                # In production, the index should be created via the CLI.
                print(f"Index '{self.index_name}' not found. Please create it via the Pinecone CLI for production use.")
                # The example from Agents.md uses a specific model.
                # For this project, we'd likely want to configure this.
                # pc.create_index(...) is discouraged in app code by Agents.md
                # For now, we will just assume the index exists.
                raise NameError(f"Index '{self.index_name}' not found.")

            self.index = self.client.Index(self.index_name)
            self.namespace = os.getenv("PINECONE_NAMESPACE", "korea-travel")

            print("✅ Pinecone connection successful.")
            
        except Exception as e:
            print(f"❌ Pinecone connection failed: {e}")
            raise

    def upsert_places(self, places):
        """
        Upserts a list of consolidated places into Pinecone.
        Pinecone with integrated embeddings will generate embeddings from 'document'.
        """
        if not places:
            return

        # Per Agents.md, batch size for text records is 96
        batch_size = 96 
        for i in range(0, len(places), batch_size):
            batch = places[i:i + batch_size]
            
            # Reformat for pinecone upsert_records
            # The 'document' field will be used for embedding generation by the integrated model
            records = [
                {
                    "id": place['id'], 
                    "text": place['document'], 
                    **place['metadata']
                } 
                for place in batch
            ]
            
            self.index.upsert_records(records=records, namespace=self.namespace)

        print(f"Upserted {len(places)} places to Pinecone in namespace '{self.namespace}'.")

    def get_place(self, place_id):
        """
        Fetches a record from Pinecone by its ID.
        """
        if not place_id:
            return None
            
        return self.index.fetch(ids=[place_id], namespace=self.namespace)
