import os
import sys
import json
import time
from pathlib import Path
from typing import List, Optional, Union
from flask import Flask, jsonify, request  # Import Flask
from google.cloud import tasks_v2
from google.protobuf import timestamp_pb2

# Add the project root to the system path to allow for absolute imports
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))
from common.clients import get_firestore, get_storage, get_cloud_tasks, initialize_vertexai

import vertexai
from vertexai.generative_models import GenerativeModel, Part, GenerationConfig, SafetySetting, HarmCategory, HarmBlockThreshold # <-- IMPORT NEEDED VERTEX AI CLASSES

# --- Flask App Initialization ---
app = Flask(__name__)

# --- Client Initialization ---
try:
    initialize_vertexai()
    storage_client = get_storage()
    firestore_client = get_firestore()
    cloud_tasks_client = get_cloud_tasks()
    print("All clients initialized successfully.")
except Exception as e:
    print(f"FATAL: Client initialization failed: {e}")
    # In a server context, you might want to exit or handle this gracefully
    # exit(1) 

try:
    queue_path = cloud_tasks_client.queue_path(
        os.getenv("GOOGLE_CLOUD_PROJECT"),
        os.getenv("GOOGLE_CLOUD_LOCATION"), 
        os.getenv("LOCATION_CLEANER_QUEUE_NAME")
    )
    print("Cloud Tasks queue path set.")
except Exception as e:
    print(f"Warning: Could not set Cloud Tasks queue path: {e}")
    # This might not be fatal if task queuing is not always required

# Initialize the Gemini Model via Vertex AI
try:
    gemini_model = GenerativeModel("gemini-1.0-pro-vision") # Use a known stable model
    print(f"Gemini model initialized: {gemini_model._model_name}") 
except Exception as e:
    print(f"Error initializing Gemini model: {e}")

# Define the response schema structure
RESPONSE_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "is_korea": {"type": "boolean"},
            "category": {"type": "string"},
            "food_type": {"type": "string"},
            "main_subject": {"type": "string"},
            "detailed_description": {"type": "string"},
            "actions": {
                "type": "array",
                "items": {"type": "string"}
            },
            "setting": {"type": "string"},
            "key_objects": {
                "type": "array",
                "items": {"type": "string"}
            },
            "mood": {"type": "string"},
            "group_size": {"type": "integer"},
            "location": {
                "type": "object",
                "properties": {
                    "location_type": {"type": "string"},
                    "location": {"type": "string"}
                }
            },
            "transcript": {"type": "string"},
            "transcript_en": {"type": "string"},
             # Added OCR field based on prompt description
            "ocr_text": {"type": "string"},
            "relevant_caption": {"type": "boolean"},
            "estimated_cost": {"type": "string"},
            "recommended_time": {"type": "string"},
            "accessibility": {"type": "string"},
            "local_insights": {"type": "string"}
        },
        "required": [
            "is_korea", "category", "main_subject", "detailed_description",
            "actions", "setting", "key_objects", "mood", "group_size",
            "location", "transcript", "transcript_en", "ocr_text", "relevant_caption",
            "estimated_cost", "recommended_time", "accessibility", "local_insights"
        ]
    }
}

def process_video_with_gemini(video_path, caption, location=None):
    """Process a video using Gemini API and return the analysis."""
    try:
        # Get the video URL from GCS
        # Ensure the video path doesn't already contain the folder structure
        base_video_path = os.path.basename(str(video_path))
        video_url = f"gs://{os.getenv('GCS_BUCKET_NAME')}/videos/{base_video_path}.mp4"
        print(f"Using video URL: {video_url}")

        # Use the gs:// URL with Gemini
        video_part = Part.from_uri(uri=video_url, mime_type="video/mp4")

        # Construct prompt
        prompt_template = """
            Analyze the provided video and its context (caption, location) to extract travel-related information. Structure your response as a JSON list, where each element in the list corresponds to a distinct activity or subject shown in the video and conforms to the provided RESPONSE_SCHEMA.

            Follow these steps for EACH distinct activity/subject identified:

            1.  **Location Check (`is_korea`)**: Determine if the primary location shown is in Korea. Set `is_korea` to `true` or `false`. But not only in korea, but also is related to any kind of activities one can do in korea.
            2.  **Category (`category`)**: Identify the main category. Examples: Travel Destination, Shopping, Food, Cultural Experience, Cafe, Nature, Activity. If none fit well, provide the most relevant specific category.
            3.  **Main Subject (`main_subject`)**: Briefly state the primary focus of this specific segment (e.g., "Eating Bibimbap", "Hiking Bukhansan", "Shopping in Myeongdong").
            4.  **Food Details (`food_type`)**: If `category` is 'Food' or food is central, describe the type of food, including cultural or regional significance if known. Otherwise, set to "N/A".
            5.  **Detailed Description (`detailed_description`)**: Describe the scene and activity in detail. What is shown? What is the atmosphere like? Mention key visual and auditory elements. Include any practical tips mentioned or implied in the video. Phrase it like you are explaining it to a user without telling its from a video.
            6.  **Actions (`actions`)**: List the main actions performed by people in this segment (e.g., "eating", "walking", "taking photos", "shopping", "cooking").
            7.  **Setting (`setting`)**: Describe the immediate environment (e.g., "busy street market", "modern minimalist cafe", "scenic mountain trail", "historic palace grounds").
            8.  **Key Objects (`key_objects`)**: List important non-human elements featured (e.g., "N Seoul Tower", "Gyeongbok Palace", "specific cosmetic product", "street food stall", "unique architecture").
            9.  **Mood (`mood`)**: Describe the overall feeling conveyed (e.g., "Exciting", "Relaxing", "Informative", "Delicious", "Adventurous").
            10. **Group Size (`group_size`)**: Recommend an ideal group size for this activity based on the video. Use -1 if group size is irrelevant or not suggested.
            11. **Location Details (`location`)**: Provide the location details.
                    * `location_type`: Type of place (e.g., Restaurant, Park, Shop, Museum, Neighborhood).
                    * `location`: The most specific name and/or address identifiable (e.g., "Seoul, Myeongdong, StyleNanda Pink Hotel", "Busan, Haeundae Beach"). Use "N/A" if not identifiable.
            12. **Transcription (`transcript`, `transcript_en`)**: Transcribe any speech in the original language into the `transcript` field. If speech exists and is not in English, provide an English translation in `transcript_en`. If no speech, or already English, use "N/A" for the respective field as appropriate.
            13. **OCR (`ocr_text`)**: Extract any relevant text visible in the video frames (signs, menus, captions baked into the video). Concatenate relevant text snippets. Use "N/A" if no relevant text is found.
            14. **Caption Relevance (`relevant_caption`)**: Evaluate if the provided text `caption` is relevant and informative about the video content. Set to `true` or `false`.
            15. **Inferred Details (`estimated_cost`, `recommended_time`, `accessibility`, `local_insights`)**: Based *only* on the video content, caption, and general knowledge related to the context, provide estimations or insights for these fields. Use standard indicators (e.g., Cost: $, $$, $$$; Time: Season, Time of Day; Accessibility: Wheelchair Friendly, Requires Walking). If the information cannot be reasonably determined, use "N/A".

            **Important:**
            * If the video clearly shows multiple distinct activities or locations (e.g., starts in a cafe, then moves to shopping), create a separate JSON object within the main list for each distinct part.
            * Ensure the entire output is a single, valid JSON list `[]` conforming strictly to the provided schema structure, even if the list contains only one element. Output ONLY the JSON list, without any surrounding text or markdown formatting like ```json ... ```.
            * Fill all required fields for each JSON object, using "N/A" where explicitly allowed or when information cannot be determined.

            **RESPONSE_SCHEMA:**
            ```json
            {RESPONSE_SCHEMA}
            ```

            **Additional Context:**
            Caption: {caption}
            {location_info}
        """

        location_info = f"Location: {location}" if location else ""
        prompt = prompt_template.format(RESPONSE_SCHEMA=RESPONSE_SCHEMA, caption=caption, location_info=location_info)

        # --- Generation Configuration ---
        generation_config = GenerationConfig(
            response_mime_type="application/json", # Request JSON output
            temperature=0.2, # Lower temperature for structured output
            top_p=0.95,
            top_k=40
        )

        # --- Safety Settings ---
        safety_settings = {
            HarmCategory.HARM_CATEGORY_HARASSMENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_HATE_SPEECH: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_SEXUALLY_EXPLICIT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
            HarmCategory.HARM_CATEGORY_DANGEROUS_CONTENT: HarmBlockThreshold.BLOCK_MEDIUM_AND_ABOVE,
        }

        # Generate response
        response = gemini_model.generate_content(
            contents=[video_part, prompt],
            generation_config=generation_config,
            safety_settings=safety_settings,
            # stream=False # Ensure non-streaming response
        )

        # Parse the response text as JSON
        # With response_mime_type="application/json", Vertex should return valid JSON directly
        try:
            # Access the JSON directly if the API structure provides it, otherwise parse response.text
            # Assuming response.text contains the JSON string based on previous code
            if hasattr(response, 'text') and response.text:
                 # Basic cleaning in case markdown persists despite mime type request
                cleaned_response = response.text.strip()
                if cleaned_response.startswith("```json"):
                    cleaned_response = cleaned_response[7:]
                if cleaned_response.endswith("```"):
                    cleaned_response = cleaned_response[:-3]
                cleaned_response = cleaned_response.strip()

                return json.loads(cleaned_response)
            else:
                 print("Error: Gemini response did not contain text.")
                 # Log the full response for debugging if possible
                 print(f"Full Gemini Response: {response}")
                 return None
        except json.JSONDecodeError as json_error:
            print(f"JSONDecodeError despite requesting JSON MIME type: {str(json_error)}")
            print(f"Malformed response text: {response.text if hasattr(response, 'text') else 'No text attribute'}")
            # Fallback to JSON fixing might still be needed if the model fails compliance
            fixed_json = fix_json_with_gemini(response.text)
            if fixed_json:
                try:
                    return json.loads(fixed_json)
                except json.JSONDecodeError:
                    print("Error: Failed to fix JSON format even after Gemini correction.")
                    return None
            else:
                print("Failed to fix JSON using Gemini.")
                return None
        except Exception as e:
             print(f"An unexpected error occurred during Gemini response parsing: {str(e)}")
             print(f"Full Gemini Response: {response}")
             return None


    except Exception as e:
        print(f"Error processing video with Gemini: {str(e)}")
        # For better debugging, can use:
        import traceback
        print(traceback.format_exc())
        return None

def fix_json_with_gemini(malformed_json):
    """Use Gemini Flash API to fix malformed JSON."""
    print(f"Attempting to fix malformed JSON: {malformed_json[:500]}...") # Log start and part of the input
    try:
        # Use a potentially faster/cheaper model if available for utility tasks
        # If not, use the same model
        fixer_model = GenerativeModel("gemini-2.5-flash-preview-04-17") # Or keep the main gemini_model

        # Create a prompt to fix the JSON
        fix_prompt = f"""
        The following text is supposed to be a valid JSON list conforming to a specific schema, but it has formatting errors or includes extraneous text/markdown.
        Correct the issues and return ONLY the valid JSON list.
        Do not include any explanation, introductory text, or markdown code blocks (```json ... ```).
        The output MUST start directly with `[` and end directly with `]`.

        Malformed Text:
        ```
        {malformed_json}
        ```

        Return only the corrected JSON list:
        """

        # Use specific generation settings optimized for structured output correction
        fix_generation_config = GenerationConfig(
            # response_mime_type="application/json", # Request JSON output even for fixing
            temperature=0.1,  # Low temperature for deterministic correction
            top_p=0.9,
            top_k=20,
        )


        response = fixer_model.generate_content(
            contents=fix_prompt,
            generation_config=fix_generation_config,
            safety_settings=safety_settings,
            # stream=False
        )

        # Return only the fixed JSON text
        if not hasattr(response, 'text') or not response.text:
            print("Error: JSON fixing response was empty.")
            print(f"Fixer Response: {response}")
            return None

        fixed_json = response.text.strip()
        # Aggressive cleaning for common model mistakes
        if fixed_json.startswith("```json"):
             fixed_json = fixed_json[7:]
        if fixed_json.endswith("```"):
            fixed_json = fixed_json[:-3]
        fixed_json = fixed_json.strip() # Remove leading/trailing whitespace

        # Validate that the fixed JSON is valid
        try:
            json.loads(fixed_json)  # This will raise a JSONDecodeError if still invalid
            print("Successfully fixed JSON.")
            return fixed_json
        except json.JSONDecodeError as final_json_error:
             print(f"Error: JSON still invalid after correction attempt: {final_json_error}")
             print(f"Attempted fix result: {fixed_json[:500]}...")
             return None

    except Exception as e:
        print(f"Error fixing JSON with Gemini: {str(e)}")
        # import traceback
        # print(traceback.format_exc())
        return None

def get_next_video_to_process():
    """Get the next video from Firestore that has state=0."""
    try:
        videos_ref = firestore_client.collection("instagram_videos")
        query = videos_ref.where("state", "==", 0).limit(1).stream() # Use stream() directly

        for doc in query:
            return doc.to_dict(), doc.id
        return None, None # No documents found
    except Exception as e:
        print(f"Error querying Firestore for next video: {str(e)}")
        return None, None


def update_video_state(video_id, state):
    """Update the state of a video in Firestore."""
    try:
        videos_ref = firestore_client.collection("instagram_videos")
        videos_ref.document(video_id).update({"state": state})
        print(f"Updated video {video_id} state to {state}")
    except Exception as e:
        print(f"Error updating Firestore state for video {video_id}: {str(e)}")


def create_place_documents(places_data, source_video_id, source_video_data):
    """Create documents in the places collection for each place found."""
    places_ref = firestore_client.collection("places")
    created_count = 0
    errors = []

    if not isinstance(places_data, list):
        print(f"Error: places_data is not a list for video {source_video_id}. Data: {places_data}")
        errors.append("Invalid format for places data (not a list)")
        return created_count, errors

    for i, place in enumerate(places_data):
         if not isinstance(place, dict):
            print(f"Error: Item {i} in places_data is not a dictionary for video {source_video_id}. Item: {place}")
            errors.append(f"Invalid format for place item {i} (not a dictionary)")
            continue
         try:
            # Create a new document with auto-generated ID
            new_place = {
                "source_video_id": source_video_id,
                "source_video_data": source_video_data,
                "is_korea": place.get("is_korea"),
                "is_liked": source_video_data.get("is_liked"),
                "category": place.get("category"),
                "food_type": place.get("food_type"),
                "main_subject": place.get("main_subject"),
                "detailed_description": place.get("detailed_description"),
                "actions": place.get("actions"),
                "setting": place.get("setting"),
                "key_objects": place.get("key_objects"),
                "mood": place.get("mood"),
                "group_size": place.get("group_size"),
                "location": place.get("location"),
                "transcript": place.get("transcript"),
                "transcript_en": place.get("transcript_en"),
                "ocr_text": place.get("ocr_text"), # Include OCR text
                "relevant_caption": place.get("relevant_caption"),
                "estimated_cost": place.get("estimated_cost"),
                "recommended_time": place.get("recommended_time"),
                "accessibility": place.get("accessibility"),
                "local_insights": place.get("local_insights"),
                "created_at": firestore.SERVER_TIMESTAMP
            }

            # Add the document to Firestore
            places_ref.add(new_place)
            created_count += 1
         except Exception as e:
            error_msg = f"Error creating place document {i+1} for video {source_video_id}: {str(e)}"
            print(error_msg)
            errors.append(error_msg)
            # Decide if you want to stop creating places for this video on first error, or continue
            # continue

    print(f"Created {created_count} place documents for video {source_video_id}.")
    if errors:
        print(f"Encountered {len(errors)} errors during place creation for video {source_video_id}.")

    return created_count, errors


# --- Flask Routes ---
@app.route('/process', methods=['POST'])
def process_videos_request():
    """
    Handles POST requests to process videos.
    Processes up to 100 videos with state=0 from Firestore.
    Queues a Cloud Task to trigger the location cleaner service afterwards.
    """
    processed_count = 0
    success_count = 0
    error_count = 0
    max_iterations = 100 # Limit processing per request
    more_videos_available_check = False # Flag to track if the loop exited because it found a video

    print(f"Received /process request. Starting batch processing (max {max_iterations})...")

    while processed_count < max_iterations:
        # Get next video to process
        video_data, video_id = get_next_video_to_process()
        more_videos_available_check = (video_data is not None and video_id is not None) # Update flag

        if not more_videos_available_check:
            print("No more videos with state=0 found.")
            break # Exit loop if no more videos

        processed_count += 1
        print(f"Processing video {processed_count}/{max_iterations}: {video_id}...")

        # Get video details
        caption = video_data.get("text", "")
        location_data = video_data.get("location", None)
        location_str = ""
        if isinstance(location_data, dict):
            location_str = location_data.get("name") or location_data.get("address") or json.dumps(location_data)
        elif isinstance(location_data, str):
            location_str = location_data
        video_path = video_data.get("pk", "")
        if not video_path:
             print(f"Error: Missing 'pk' (video path identifier) for video {video_id}. Skipping.")
             update_video_state(video_id, -1) # Mark as error
             error_count += 1
             continue

        # Process with Gemini
        try:
            analysis = process_video_with_gemini(video_path, caption, location_str)
            if analysis:
                created_places_count, place_errors = create_place_documents(analysis, video_id, video_data)
                if not place_errors:
                    update_video_state(video_id, 1)
                    print(f"Successfully processed video {video_id}, created {created_places_count} places.")
                    success_count += 1
                else:
                     print(f"Error creating places for video {video_id}. Marking video state as error.")
                     update_video_state(video_id, -1)
                     error_count += 1
            else:
                print(f"Gemini analysis failed for video {video_id}. Marking state as error.")
                update_video_state(video_id, -1)
                error_count += 1
        except Exception as e:
            print(f"Critical error processing video {video_id}: {str(e)}")
            update_video_state(video_id, -1)
            error_count += 1

        time.sleep(0.5) # Small delay

    print(f"Batch processing finished. Processed: {processed_count}, Successful: {success_count}, Errors: {error_count}")

    # --- Trigger Location Cleaner via Cloud Task ---
    if success_count > 0 or processed_count > 0: # Trigger only if videos were processed or places potentially created
        if os.getenv("LOCATION_CLEANER_URL") and os.getenv("LOCATION_CLEANER_INVOKER_SA_EMAIL"):
            print(f"Attempting to queue task for Location Cleaner ({os.getenv('LOCATION_CLEANER_URL')}/process)...")
            try:
                task = {
                    "http_request": {
                        "http_method": tasks_v2.HttpMethod.POST,
                        "url": f"{os.getenv('LOCATION_CLEANER_URL')}/process", # Target the /process endpoint
                        "oidc_token": {
                            "service_account_email": os.getenv("LOCATION_CLEANER_INVOKER_SA_EMAIL"),
                            "audience": os.getenv("LOCATION_CLEANER_URL") # Audience should be the URL of the target service
                        },
                        "headers": {"Content-Type": "application/json"},
                        # No body needed for this trigger task, but could add if required:
                        # "body": json.dumps({"source": "gemini_analyzer"}).encode()
                    }
                }
                # Optional: Schedule task for slightly later if needed
                # in_seconds = 10
                # d = datetime.datetime.utcnow() + datetime.timedelta(seconds=in_seconds)
                # timestamp = timestamp_pb2.Timestamp()
                # timestamp.FromDatetime(d)
                # task['schedule_time'] = timestamp

                created_task = cloud_tasks_client.create_task(parent=queue_path, task=task)
                print(f"Successfully created Cloud Task: {created_task.name}")

            except Exception as e:
                print(f"Error creating Cloud Task for Location Cleaner: {e}")
                # Log this error, but don't necessarily fail the analyzer request response
        else:
             print("Skipping Cloud Task creation: LOCATION_CLEANER_URL or LOCATION_CLEANER_INVOKER_SA_EMAIL not set.")
    else:
         print("Skipping Cloud Task creation as no videos were successfully processed or attempted in this batch.")
    # --- End Trigger ---


    return jsonify({
        "message": "Processing batch finished.",
        "videos_processed_in_batch": processed_count,
        "successful_videos": success_count,
        "failed_videos": error_count,
        "more_videos_available": more_videos_available_check # Use the flag updated within the loop
    }), 200


# Add a new function after process_video_with_gemini to run direct analysis
def direct_analyze_video(video_id, video_data):
    """
    Directly analyze a video with Gemini and create place documents.
    This function can be called from external scripts without HTTP endpoints.
    
    Args:
        video_id: The Firestore document ID of the video
        video_data: The video data dictionary
        
    Returns:
        Tuple of (success_boolean, created_places_count)
    """
    try:
        # Get video details for analysis
        caption = video_data.get("text", "")
        location_data = video_data.get("location", None)
        location_str = ""
        if isinstance(location_data, dict):
            location_str = location_data.get("name") or location_data.get("address") or ""
        elif isinstance(location_data, str):
            location_str = location_data
        
        video_path = video_data.get("pk", "")
        if not video_path:
            print(f"Missing 'pk' (video path identifier) for video {video_id}.")
            update_video_state(video_id, -1)  # Mark as error
            return False, 0
        
        # Process with Gemini
        analysis = process_video_with_gemini(video_path, caption, location_str)
        if analysis:
            created_places_count, place_errors = create_place_documents(analysis, video_id, video_data)
            if not place_errors:
                update_video_state(video_id, 1)
                print(f"Successfully analyzed video {video_id}, created {created_places_count} places.")
                return True, created_places_count
            else:
                print(f"Error creating places for video {video_id}.")
                update_video_state(video_id, -1)
                return False, 0
        else:
            print(f"Gemini analysis failed for video {video_id}.")
            update_video_state(video_id, -1)
            return False, 0
    
    except Exception as e:
        print(f"Critical error processing video {video_id}: {str(e)}")
        update_video_state(video_id, -1)
        return False, 0


if __name__ == "__main__":
    # Get the port number from the environment variable PORT (used by Cloud Run)
    # Default to 8080 for local development
    port = int(os.environ.get("PORT", 8080))
    # Run the Flask development server
    # Host '0.0.0.0' makes it accessible from outside the container/machine
    app.run(debug=False, host='0.0.0.0', port=port) # Turn debug=False for production
