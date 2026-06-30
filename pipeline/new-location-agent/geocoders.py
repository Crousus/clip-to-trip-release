import os
import requests
from google.maps import places_v1
from typing import List, Dict, Any, Optional

class GoogleMapsGeocoder:
    """
    A wrapper for the new Google Maps Places API (places_v1).
    """
    def __init__(self, region_code: Optional[str] = None):
        """
        Initializes the Google Maps Places v1 client.
        
        Args:
            region_code: The CLDR two-character region code (e.g. 'IT', 'CH') to bias results.
        """
        self.region_code = region_code
        try:
            # This uses the GOOGLE_API_KEY from the environment automatically
            self.client = places_v1.PlacesClient(
                client_options={"api_key": os.getenv("GOOGLE_API_KEY_PLACES")}
            )
            print(f"✅ Google Maps PlacesClient (v1) initialized (Region: {self.region_code}).")
        except Exception as e:
            print(f"❌ Failed to initialize Google Maps PlacesClient: {e}")
            self.client = None

    def search(self, query: str, num_candidates: int = 3) -> List[Dict[str, Any]]:
        """
        Searches for a location using the new Google Places API (Text Search).

        Args:
            query: The search term.
            num_candidates: The number of candidates to return.

        Returns:
            A list of candidate locations, standardized for the agent.
        """
        if not self.client:
            return []

        # Define the request
        request_args = {
            "text_query": query,
            "max_result_count": num_candidates
        }
        
        if self.region_code:
            request_args["region_code"] = self.region_code

        request = places_v1.SearchTextRequest(**request_args)

        # Set the field mask for the response
        field_mask = "places.id,places.displayName,places.formattedAddress,places.location"

        candidates = []
        try:
            # Make the API call
            response = self.client.search_text(request=request, metadata=[("x-goog-fieldmask", field_mask)])

            # Process the response
            for place in response.places:
                lat = place.location.latitude
                lng = place.location.longitude

                if lat is not None and lng is not None:
                    candidates.append({
                        "name": place.display_name.text,
                        "address": place.formatted_address,
                        "place_id": place.id,
                        "geometry": {"lat": lat, "lng": lng},
                        "source": "google"
                    })
            return candidates
        except Exception as e:
            print(f"❌ Error during Google Places (New) search for '{query}': {e}")
            return []

class KakaoMapsGeocoder:
    """
    A wrapper for the Kakao Maps Keyword Search API.
    """
    def __init__(self):
        """
        Initializes settings for Kakao Maps API requests.
        """
        self.api_key = os.getenv("KAKAO_API_KEY")
        if not self.api_key:
            raise ValueError("KAKAO_API_KEY environment variable not set.")
        self.base_url = "https://dapi.kakao.com/v2/local/search/keyword.json"
        self.headers = {"Authorization": f"KakaoAK {self.api_key}"}
        print("✅ Kakao Maps Geocoder initialized.")

    def search(self, query: str, num_candidates: int = 3) -> List[Dict[str, Any]]:
        """
        Searches for a location using Kakao Maps API.

        Args:
            query: The search term.
            num_candidates: The number of candidates to return.

        Returns:
            A list of candidate locations, standardized for the agent.
        """
        params = {"query": query, "size": num_candidates}
        candidates = []
        try:
            response = requests.get(self.base_url, headers=self.headers, params=params)
            response.raise_for_status()
            data = response.json()

            for doc in data.get('documents', []):
                lat = float(doc.get('y', 0))
                lng = float(doc.get('x', 0))
                
                if lat and lng:
                    candidates.append({
                        "name": doc.get('place_name'),
                        "address": doc.get('address_name'),
                        "place_id": doc.get('id'),
                        "geometry": {"lat": lat, "lng": lng},
                        "source": "kakao"
                    })
            return candidates
        except requests.exceptions.RequestException as e:
            print(f"❌ API Error during Kakao Maps search for '{query}': {e}")
            return []
        except Exception as e:
            print(f"❌ Unexpected error during Kakao Maps search for '{query}': {e}")
            return []

# Example of how to use the geocoders
if __name__ == '__main__':
    google_geocoder = GoogleMapsGeocoder()
    kakao_geocoder = KakaoMapsGeocoder()

    search_query = "Gyeongbok Palace"
    
    print(f"\n--- Searching Google for: '{search_query}' ---")
    google_results = google_geocoder.search(search_query)
    if google_results:
        for r in google_results:
            print(f"  - Name: {r['name']}, Place ID: {r['place_id']}")
    else:
        print("  No results from Google.")

    print(f"\n--- Searching Kakao for: '{search_query}' ---")
    kakao_results = kakao_geocoder.search(search_query)
    if kakao_results:
        for r in kakao_results:
            print(f"  - Name: {r['name']}, Place ID: {r['place_id']}")
    else:
        print("  No results from Kakao.")
