import asyncio
import sys
from config import get_config
from core_analyzer import Analyzer

async def main():
    """
    Main function to run the video analysis for Italy.
    """
    try:
        italy_config = get_config("italy")
        analyzer = Analyzer(italy_config)
        await analyzer.run()
    except ValueError as e:
        print(f"Error: {e}")
        sys.exit(1)
    except Exception as e:
        print(f"An unexpected error occurred: {e}")
        sys.exit(1)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Process interrupted by user.")
