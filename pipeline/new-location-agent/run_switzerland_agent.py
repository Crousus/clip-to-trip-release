import sys
from main import main_loop

if __name__ == "__main__":
    """
    Dedicated entry point for running the Geospatial Enrichment Agent for Switzerland.
    """
    try:
        main_loop("switzerland")
    except Exception as e:
        print(f"An unexpected error occurred in the Switzerland agent runner: {e}")
        sys.exit(1)
