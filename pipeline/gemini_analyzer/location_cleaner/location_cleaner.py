import json
import os
from pathlib import Path
import vertexai
from vertexai.generative_models import GenerativeModel, GenerationConfig, SafetySetting, HarmCategory, HarmBlockThreshold
from typing import Dict, List, Any
import re
import time
from flask import Flask, jsonify, request
from google.cloud import firestore
from google.oauth2 import service_account
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize Flask app
app = Flask(__name__)

# Initialize Vertex AI
GCP_SCOPES = ['https://www.googleapis.com/auth/cloud-platform']
try:
    # Assuming credentials are in the same place relative to this script
    # If not, adjust the path or use environment variables
    credentials_path = os.getenv("VERTEX_CREDENTIALS_PATH", "../../storage-credentials.json") # Adjust path relative to location_cleaner
    firestore_credentials_path = os.getenv("FIRESTORE_CREDENTIALS_PATH", "../../firebase-credentials.json") # Adjust path

    vertex_credentials = service_account.Credentials.from_service_account_file(
        credentials_path,
        scopes=GCP_SCOPES
    )
    vertex_project_id = vertex_credentials.project_id
    vertex_location = os.getenv("GOOGLE_CLOUD_LOCATION", "us-central1") # Make sure this location is correct

    vertexai.init(project=vertex_project_id, location=vertex_location, credentials=vertex_credentials)
    print(f"Location Cleaner: Vertex AI initialized for project: {vertex_project_id} in location: {vertex_location}")

    # Initialize the model (using Flash as in the original location_cleaner)
    model = GenerativeModel("gemini-1.5-flash-preview-0514") # Or gemini-pro-flash, etc.
    print(f"Location Cleaner: Using Gemini model: {model._model_name}")

    # Initialize Firestore client
    firestore_credentials = service_account.Credentials.from_service_account_file(firestore_credentials_path)
    firestore_client = firestore.Client(credentials=firestore_credentials)
    print("Location Cleaner: Firestore client initialized.")

except Exception as e:
    print(f"Location Cleaner: Error initializing Vertex AI/Firestore client: {e}")
    # Handle initialization failure appropriately
    # exit() # Avoid exiting in a server context

def get_korean_search_term(location_name: str, address: str) -> str:
    """Use Gemini (via Vertex AI) to generate a Korean search term for Kakao API."""
    prompt = f"""
    Given this location name: "{location_name}" and address: "{address}"
    Please provide a Korean search term that would work best for the Kakao Maps API.
    The search term should be in Korean and should be specific enough to find the exact location.
    Output ONLY the Korean search term, nothing else. No extra explanation or formatting.
    """
    try:
        # Configure generation for simple text output
        generation_config = GenerationConfig(
            temperature=0.1,
            top_p=0.9,
            top_k=20,
            max_output_tokens=100 # Search term should be relatively short
        )
        safety_settings = {
            HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_LOW_AND_ABOVE,
        }

        response = model.generate_content(
            prompt,
            generation_config=generation_config,
            safety_settings=safety_settings
            )

        if hasattr(response, 'text') and response.text:
            korean_term = response.text.strip()
            # Additional cleaning just in case
            korean_term = re.sub(r'[^가-힣\s\w]+', '', korean_term) # Keep Hangul, spaces, alphanumeric
            korean_term = ' '.join(korean_term.split()) # Normalize spaces
            print(f"Location: {location_name}, Address: {address} -> Korean search term: '{korean_term}'")
            return korean_term
        else:
            print(f"Warning: Gemini did not return text for '{location_name}'. Response: {response}")
            return "N/A" # Return N/A or raise error if term is crucial

    except Exception as e:
        print(f"Error generating Korean search term for '{location_name}': {str(e)}")
        return "N/A" # Indicate error

def get_places_to_process(limit=100):
    """Get places from Firestore that need processing (state=0 or missing)."""
    places_ref = firestore_client.collection("places")
    processed_ids = set() # To avoid processing the same doc twice if it matches both queries
    places_to_process = []

    try:
        # Query 1: is_korea=True, state=0
        query_state_0 = places_ref.where("is_korea", "==", True).where("state", "==", 0).limit(limit).stream()
        count = 0
        for doc in query_state_0:
            if count < limit:
                places_to_process.append((doc.id, doc.to_dict()))
                processed_ids.add(doc.id)
                count += 1
            else:
                break
        print(f"Found {count} places with state=0.")

        # Query 2: is_korea=True, state does not exist (only if limit not reached)
        # Firestore doesn't directly support 'field does not exist'.
        # A common workaround is inequality checks ( < '' and > '' ), but that might not work reliably or be efficient.
        # Alternative: Query without state filter and filter client-side (less efficient for large datasets)
        # Here, we'll just fetch state=0 for simplicity and efficiency, assuming state will be added eventually.
        # If querying for missing 'state' is essential, a more complex approach might be needed (e.g., separate Cloud Function/batch job to add state=0 initially).

        # For now, we rely only on the state=0 query which is more explicit for processing needed.
        # If documents *must* be processed without a state field, the logic would need adjusting.

        # # Example if client-side filtering was needed (less efficient):
        # remaining_limit = limit - len(places_to_process)
        # if remaining_limit > 0:
        #     query_no_state_filter = places_ref.where("is_korea", "==", True).limit(limit * 2) # Fetch more to hopefully find some without state
        #     for doc in query_no_state_filter.stream():
        #         if len(places_to_process) >= limit:
        #             break
        #         if doc.id not in processed_ids:
        #             doc_data = doc.to_dict()
        #             if "state" not in doc_data:
        #                 places_to_process.append((doc.id, doc_data))
        #                 processed_ids.add(doc.id)
        #     print(f"Found {len(places_to_process) - count} additional places with missing state field (after client-side filtering).")

    except Exception as e:
        print(f"Error querying Firestore for places: {str(e)}")
        # Handle error appropriately

    print(f"Total {len(places_to_process)} places queued for processing in this batch.")
    return places_to_process

def process_place(doc_id: str, place_data: Dict[str, Any]):
    """Process a single place document."""
    try:
        name = place_data.get("main_subject") or place_data.get("category") or "Unknown Location"
        location_info = place_data.get("location", {})
        address = location_info.get("location", "") # This seems to be the field used previously

        if not address or address == "N/A":
            print(f"Skipping {doc_id} ('{name}') - No valid address found ('{address}')")
            # Mark as error or skipped state? State -2 might mean skipped due to missing info.
            update_data = {"state": -2, "processing_error": "Missing address"}
        else:
            korean_search_term = get_korean_search_term(name, address)

            if korean_search_term == "N/A": # Check if Gemini failed
                 update_data = {"state": -1, "processing_error": "Failed to generate Korean search term"}
            else:
                update_data = {
                    "korean_search_term": korean_search_term,
                    "state": 1  # Mark as successfully processed
                }

        # Update Firestore
        place_ref = firestore_client.collection("places").document(doc_id)
        place_ref.update(update_data)
        print(f"Updated place {doc_id} with state: {update_data['state']}")
        return update_data['state'] > 0 # Return True only on success (state=1)

    except Exception as e:
        print(f"Error processing place {doc_id}: {str(e)}")
        # Mark as error in Firestore
        try:
            place_ref = firestore_client.collection("places").document(doc_id)
            place_ref.update({"state": -1, "processing_error": str(e)})
        except Exception as update_e:
             print(f"Failed to mark place {doc_id} as error in Firestore: {update_e}")
        return False

# Flask route
@app.route('/process', methods=['POST'])
def process_places_request():
    """
    Handles POST requests to process places.
    Processes up to N places needing Korean search terms.
    """
    processed_count = 0
    success_count = 0
    error_count = 0
    skipped_count = 0
    max_iterations = 100 # Limit processing per request

    print(f"Location Cleaner: Received /process request. Starting batch processing (max {max_iterations})...")

    places_to_process = get_places_to_process(limit=max_iterations)

    if not places_to_process:
        print("Location Cleaner: No places found needing processing in this batch.")
        return jsonify({
            "message": "No places found needing processing.",
            "places_processed_in_batch": 0,
            "successful_places": 0,
            "failed_places": 0,
             "skipped_places": 0,
        }), 200

    for doc_id, place_data in places_to_process:
        processed_count += 1
        print(f"Location Cleaner: Processing place {processed_count}/{len(places_to_process)}: {doc_id}...")
        try:
             success = process_place(doc_id, place_data)
             if success:
                 success_count += 1
             else:
                 # Check the state we set in process_place for more detailed counting
                 place_ref = firestore_client.collection("places").document(doc_id).get()
                 final_state = place_ref.to_dict().get('state', -1)
                 if final_state == -2: # Skipped
                     skipped_count += 1
                     print(f"Place {doc_id} skipped.")
                 else: # Error (-1)
                     error_count += 1
                     print(f"Place {doc_id} failed.")

        except Exception as e:
            print(f"Critical error during processing loop for {doc_id}: {str(e)}")
            error_count += 1
            # Attempt to mark as error if not already done in process_place
            try:
                firestore_client.collection("places").document(doc_id).update({"state": -1, "processing_error": f"Outer loop error: {str(e)}"})
            except Exception as update_e:
                print(f"Failed to mark place {doc_id} as error after outer loop exception: {update_e}")


        # Optional: Add a small delay
        time.sleep(0.2) # Small delay between places

    print(f"Location Cleaner: Batch finished. Processed: {processed_count}, Successful: {success_count}, Errors: {error_count}, Skipped: {skipped_count}")

    return jsonify({
        "message": "Place processing batch finished.",
        "places_processed_in_batch": processed_count,
        "successful_places": success_count,
        "failed_places": error_count,
        "skipped_places": skipped_count,
    }), 200

# Main execution
if __name__ == "__main__":
    # Cloud Run expects the app to listen on the port specified by $PORT
    port = int(os.environ.get("PORT", 8081)) # Use 8081 to avoid conflict if run locally with analyzer
    print(f"Location Cleaner: Starting Flask server on port {port}")
    # Run the Flask development server (use a proper WSGI server like gunicorn in production)
    app.run(debug=False, host='0.0.0.0', port=port) # Turn debug=False for production/Cloud Run
