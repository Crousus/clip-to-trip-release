# Consolidation Service for Travel Videos

This service consolidates travel video-derived documents from MongoDB, deduplicates them, generates semantic embeddings using Google's Vertex AI, and stores the results in ChromaDB for vector search.

## Setup

### 1. Prerequisites
- Python 3.8+
- Docker and Docker Compose
- Access to a MongoDB instance
- A Google Cloud Platform project with Vertex AI enabled.

### 2. Environment Variables
This service is configured via a central `config.env` file in the root of the repository. Copy the `config.env.example` to `config.env` and fill in the required values.

The following variables are used by this service:
- `MONGODB_URI`: The connection string for your MongoDB instance.
- `CHROMA_HOST`: The hostname for the ChromaDB instance.
- `CHROMA_PORT`: The port for the ChromaDB instance.
- `GOOGLE_APPLICATION_CREDENTIALS`: Path to your GCP service account JSON file.
- `GOOGLE_CLOUD_PROJECT`: Your GCP project ID.
- `GOOGLE_CLOUD_LOCATION`: Your GCP project location (e.g., `us-central1`).
- `EMBEDDING_MODEL_NAME`: The name of the Vertex AI embedding model to use (e.g., `textembedding-gecko@003`).

### 3. Install Dependencies
Install the required Python packages using pip:
```bash
pip install -r requirements.txt
```

### 4. Start ChromaDB
A `docker-compose.yml` file is provided to run a ChromaDB instance.
```bash
docker-compose up -d
```
This will start a ChromaDB server on the host and port specified in your `config.env`.

## Running the Service

Once the setup is complete, you can start the consolidation service by running the main script:
```bash
python main.py
```

The service will run in a continuous loop, fetching batches of unprocessed documents from MongoDB, consolidating them, and storing them in ChromaDB. You can stop the service by pressing `Ctrl+C`.
