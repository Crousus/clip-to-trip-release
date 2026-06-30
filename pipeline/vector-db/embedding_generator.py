import os
import sys
from vertexai.language_models import TextEmbeddingInput, TextEmbeddingModel

# Add the project root to the system path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from common.clients import initialize_vertexai

class EmbeddingGenerator:
    def __init__(self):
        try:
            # Initialize Vertex AI using the centralized client
            initialize_vertexai()
            
            # Load the embedding model
            model_name = os.getenv("EMBEDDING_MODEL_NAME", "gemini-embedding-001")
            self.model = TextEmbeddingModel.from_pretrained(model_name)
            
            print("✅ Vertex AI TextEmbeddingModel initialized.")
        except Exception as e:
            print(f"❌ TextEmbeddingModel initialization failed: {e}")
            raise

    def generate_embedding(self, text, place_data):
        """
        Generates an embedding for the given text using the Vertex AI model.
        """
        try:
            title = place_data.get('normalized_name', 'Travel Location')
            
            # The API expects a list of inputs
            inputs = [TextEmbeddingInput(text=text, title=title)]
            embeddings = self.model.get_embeddings(inputs)
            
            # The result is a list of embeddings, get the first one's values
            return embeddings[0].values

        except Exception as e:
            print(f"Error generating embedding: {e}")
            return None
