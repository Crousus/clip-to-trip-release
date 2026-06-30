import os
import sys
import json
from typing import Dict, Any, List, Optional
import vertexai
from vertexai.generative_models import GenerativeModel

# Add the project root to the system path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from common.clients import initialize_vertexai
from geocoders import GoogleMapsGeocoder, KakaoMapsGeocoder

class EnrichmentAgent:
    """
    The core agent for processing and enriching geospatial data for a specific country.
    """
    def __init__(self, country_config: Dict[str, Any]):
        """
        Initializes the agent with a country-specific configuration.
        """
        self.config = country_config
        self.google_geocoder = GoogleMapsGeocoder(region_code=self.config.get("region_code"))
        
        # Only initialize Kakao geocoder if specified in the config
        self.kakao_geocoder = None
        if "kakao" in self.config.get("geocoders", []):
            self.kakao_geocoder = KakaoMapsGeocoder()
        
        # Configure Gemini via Vertex AI
        try:
            initialize_vertexai(location="europe-west4")
            self.model = GenerativeModel(os.getenv("GEMINI_MODEL_NAME_LIGHT", "gemini-2.5-flash"))
            print("✅ Vertex AI (Gemini) model initialized.")
        except Exception as e:
            print(f"❌ Failed to initialize Vertex AI (Gemini) model: {e}")
            sys.exit(1)

    def _get_location_text(self, place_data: Dict[str, Any]) -> str:
        """Safely extracts the location text from the place data."""
        location_field = place_data.get('location')
        if isinstance(location_field, str):
            return location_field
        if isinstance(location_field, dict):
            return location_field.get('location', 'N/A')
        return 'N/A'

    def _get_search_query_from_llm(self, place_data: Dict[str, Any]) -> str:
        """
        Uses an LLM to generate an optimal search query from the place data.
        """
        if not self.model:
            return f"{place_data.get('main_subject', '')} {place_data.get('detailed_description', '')}"
        
        prompt = f"""
        You are a search query optimizer for geospatial data.
        Your goal is to convert travel video metadata into a precise short search query for Google Maps Places API.

        **Example:**
        Input:
        - Main Subject: "isiting the Spanish Steps during the spring bloom"
        - Description: "Visiting the Spanish Steps during the spring bloom Climb the famous Spanish Steps, a monumental stairway of 135 steps connecting the Piazza di Spagna with the Trinità dei Monti church above. In the spring, the steps are beautifully decorated with blooming azaleas, creating a vibrant and picturesque scene. It's a perfect spot to take a break, enjoy the atmosphere, and watch the city life unfold below.."
        - Location Text: "Rome, Italy"
        
        The Short Output Search Query:
        Spanish Steps, Rome, Italy

        **Task:**
        Based on the following information from {self.config['name']}, generate the best search query.
        The query should be super concise, specific, and in {self.config['language_hint']} if it aids precision.
        It is very important that the search query leaves no room for ambiguity.

        Input:
        - Main Subject: "{place_data.get('main_subject')}"
        - Description: "{place_data.get('detailed_description')}"
        - Original Location Text: "{self._get_location_text(place_data)}"

        Return only the optimized search query text. Do not return any other text or explanation. Just the short text
        """
        try:
            response = self.model.generate_content(prompt)
            return response.text.strip()
        except Exception as e:
            print(f"❌ LLM Error generating search query: {e}")
            return place_data.get('main_subject') # Fallback

    def _get_best_location_from_llm(self, candidates: Dict[str, List[Dict[str, Any]]], original_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Uses an LLM to analyze candidates and select the best one.
        """
        if not self.model:
            return (candidates.get('kakao') or [{}])[0] or (candidates.get('google') or [{}])[0]

        kakao_reliability_hint = "For locations in Korea, Kakao Maps is often more precise." if "kakao" in self.config.get("geocoders", []) else ""

        prompt = f"""
        You are a geospatial data analyst. Your task is to select the most accurate location for a place in {self.config['name']} from a list of candidates.

        **Context:**
        - Main Subject: "{original_data.get('main_subject')}"
        - Detailed Description: "{original_data.get('detailed_description')}"
        - Original Location Text: "{self._get_location_text(original_data)}"

        **Candidates:**
        - Google Maps Results: {json.dumps(candidates.get('google', []), indent=2)}
        - Kakao Maps Results: {json.dumps(candidates.get('kakao', []), indent=2) if 'kakao' in self.config.get("geocoders", []) else "N/A"}

        **Instructions:**
        1. Analyze the context and the candidate locations.
        2. Choose the single best match. {kakao_reliability_hint}
        3. Determine a confidence level ('high', 'medium', 'low').
        4. Return a single JSON object with your choice, containing the selected candidate and your analysis. Do not return any other text or explanation.

        **Output Format (JSON):**
        {{
          "best_candidate": {{ ... candidate data ... }},
          "confidence": "high" | "medium" | "low",
          "verified": true | false
        }}
        """
        try:
            response = self.model.generate_content(prompt)
            cleaned_response = response.text.strip().replace("```json", "").replace("```", "").strip()
            result = json.loads(cleaned_response)
            
            final_location = result.get('best_candidate', {})
            final_location['confidence'] = result.get('confidence', 'low')
            final_location['verified'] = result.get('verified', False)
            return final_location
            
        except Exception as e:
            print(f"❌ LLM Error selecting best location: {e}")
            return (candidates.get('kakao') or [{}])[0] or (candidates.get('google') or [{}])[0]

    def process_place(self, place_data: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """
        Processes a single place document to enrich it with location data.
        """
        print(f"\n🔄 Processing place: {place_data.get('main_subject', 'N/A')} (ID: {place_data.get('_id')})")
        
        # 1. Preprocessing: Generate a search query
        print("  - Step 1: Generating search query...")
        search_query = self._get_search_query_from_llm(place_data)
        print(f"    > Generated Query: '{search_query}'")

        # 2. Candidate Generation
        print("  - Step 2: Generating candidates from geocoders...")
        google_candidates = self.google_geocoder.search(search_query)
        kakao_candidates = []
        if self.kakao_geocoder:
            kakao_candidates = self.kakao_geocoder.search(search_query)

        print(f"    > Google Candidates: {google_candidates}")
        if self.kakao_geocoder:
            print(f"    > Kakao Candidates: {kakao_candidates}")
        
        all_candidates = {"google": google_candidates, "kakao": kakao_candidates}
        
        if not google_candidates and not kakao_candidates:
            print("    > No candidates found from any geocoder. Skipping.")
            return None
        
        print(f"    > Found {len(google_candidates)} Google candidates and {len(kakao_candidates)} Kakao candidates.")

        # 3. Validation and Selection
        print("  - Step 3: Validating and selecting the best candidate...")
        best_match = self._get_best_location_from_llm(all_candidates, place_data)

        if not best_match:
            print("    > Could not determine a best match. Skipping.")
            return None

        # 4. Format the final enrichment data
        enrichment_result = {
            "original": self._get_location_text(place_data),
            "geometry": best_match.get('geometry'),
            "place_id": best_match.get('place_id'),
            "source": best_match.get('source'),
            "confidence": best_match.get('confidence', 'low'),
            "verified": best_match.get('verified', False),
            "google_place_id": (google_candidates[0].get('place_id') if google_candidates else None),
            "kakao_place_id": (kakao_candidates[0].get('place_id') if kakao_candidates else None)
        }
        
        print(f"    > Best Match Found: {best_match.get('name')} (Source: {best_match.get('source')}, Confidence: {best_match.get('confidence')})")
        return enrichment_result
