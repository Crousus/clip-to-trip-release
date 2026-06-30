import sys
from main import main_loop

if __name__ == "__main__":
    """
    Dedicated entry point for running the Geospatial Enrichment Agent for South Korea.
    """
    try:
        main_loop("korea")
    except Exception as e:
        print(f"An unexpected error occurred in the Korea agent runner: {e}")
        sys.exit(1)
