# Local Geospatial Enrichment Agent

This service enriches travel video data with accurate geospatial information by fetching unprocessed entries from MongoDB, using Google and Kakao Maps APIs for candidate generation, and leveraging a Large Language Model for validation and reconciliation.

## Features

- **Continuous Processing**: Runs as a local service, continuously polling MongoDB for new data.
- **Dual Geocoding**: Utilizes both Google Maps and Kakao Maps for high-accuracy location finding, especially in South Korea.
- **LLM-Powered Validation**: Employs a Vertex AI model to validate and select the best location candidate based on contextual data.
- **Idempotent and Resumable**: Ensures that each entry is processed only once and can be safely resumed.
- **Configurable**: Settings, API keys, and database connections are managed through a central `config.env` file.

## Setup

1.  **Clone the repository** (or download the files).
2.  **Navigate to the `new-location-agent` directory.**
3.  **Create a virtual environment:**
    ```bash
    python -m venv venv
    source venv/bin/activate  # On Windows, use `venv\Scripts\activate`
    ```
4.  **Install the dependencies:**
    ```bash
    pip install -r requirements.txt
    ```
5.  **Configure your environment:**
    -   In the repository root, copy `config.env.example` to a new file named `config.env`.
    -   Fill in the required values in `config.env`. This service uses the following variables:
        - `MONGODB_URI`: The connection string for your MongoDB instance.
        - `GOOGLE_API_KEY_PLACES`: Your Google Maps Platform API key.
        - `KAKAO_API_KEY`: Your Kakao Maps API key.
        - `GOOGLE_APPLICATION_CREDENTIALS`: Path to your GCP service account JSON file.
        - `GOOGLE_CLOUD_PROJECT`: Your GCP project ID.
        - `GOOGLE_CLOUD_LOCATION`: Your GCP project location (e.g., `us-central1`).
        - `GEMINI_MODEL_NAME`: The name of the Vertex AI model to use (e.g., `gemini-pro`).

## Usage

To start the enrichment agent, run the following command from within the `new-location-agent` directory:

```bash
python main.py
```

The service will start and begin processing eligible documents from your MongoDB collection.

## Database Structure

The agent operates on a MongoDB collection (e.g., `places`). Below is the complete structure of a document that the agent reads from and writes to.

### Complete Document JSON Structure

The agent queries for documents where `is_korea` and `is_relevant` are `true`, and the `location_enrichment` field does not yet exist.

```json
{
  "_id": "ObjectId(...)",
  "source_video_id": "string", // ID of the source video
  "source_video_title": "string", // Title of the source video
  "source_channel_title": "string", // Channel of the source video
  
  // Core analysis fields read by the agent
  "is_korea": true,
  "is_relevant": true,
  "category": "string", // e.g., "Food", "Cafe", "Shopping"
  "food_type": "string", // e.g., "Traditional Korean Royal Cuisine", "N/A"
  "main_subject": "string", // e.g., "Eating Ganjang Gejang"
  "detailed_description": "string", // A vivid, second-person description for a traveler
  "actions": ["string"], // e.g., ["eating", "hiking", "shopping"]
  "setting": "string", // e.g., "Cozy traditional hanok restaurant"
  "key_objects": ["string"], // e.g., ["Gyeongbok Palace", "N Seoul Tower"]
  "mood": "string", // e.g., "Energetic", "Relaxing"
  "group_size": "integer", // Ideal group size, -1 if irrelevant
  
  // Initial location data (can be a string or object)
  "location": {
    "location_type": "string", // e.g., "Restaurant", "Cafe", "Neighborhood"
    "location": "string" // The most specific name and address possible
  },
  
  // Other fields from initial analysis
  "transcript": "string",
  "transcript_en": "string",
  "ocr_text": "string",
  "relevant_caption": "boolean",
  "estimated_cost": "string", // e.g., "Free", "$", "$$", "$$$"
  "recommended_time": "string",
  "accessibility": "string",
  "local_insights": "string",
  "grounded_knowledge": "string",
  "google_maps_link": "string", // From initial analysis, may not be accurate
  "website": "string",
  
  // --- Field added by this enrichment agent ---
  "location_enrichment": {
    "original": "<Original location text>",
    "geometry": {
      "lat": "<float>",
      "lng": "<float>"
    },
    "place_id": "<ID from the selected source>",
    "source": "'google' | 'kakao'",
    "confidence": "'high' | 'medium' | 'low'",
    "verified": "<boolean>",
    "google_place_id": "<ID of the top Google Maps candidate>",
    "kakao_place_id": "<ID of the top Kakao Maps candidate>"
  }
}
```
