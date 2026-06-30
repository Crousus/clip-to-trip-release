import asyncio
from config import get_config
from core_analyzer import Analyzer

def main():
    """
    Main function to run the video analysis for Switzerland.
    """
    try:
        switzerland_config = get_config("switzerland")
        analyzer = Analyzer(switzerland_config)
        analyzer.run()
    except ValueError as e:
        print(f"Error: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Process interrupted by user.")
