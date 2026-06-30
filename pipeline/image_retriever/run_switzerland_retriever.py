import sys
from config import get_country_config
from google_maps_retriever import GoogleMapsImageRetriever

if __name__ == "__main__":
    """
    Dedicated entry point for running the Google Maps Image Retriever for Switzerland.
    """
    try:
        config = get_country_config("switzerland")
        retriever = GoogleMapsImageRetriever(config)
        retriever.run()
    except (ValueError, KeyboardInterrupt) as e:
        print(f"Agent stopped: {e}")
        sys.exit(0)
    except Exception as e:
        print(f"An unexpected error occurred in the Switzerland retriever runner: {e}")
        sys.exit(1)
