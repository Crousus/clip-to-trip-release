import asyncio
from config import get_config
from core_analyzer import Analyzer

async def main():
    """
    Main function to run the video analysis for South Korea.
    """
    try:
        korea_config = get_config("korea")
        analyzer = Analyzer(korea_config)
        await analyzer.run()
    except ValueError as e:
        print(f"Error: {e}")
    except Exception as e:
        print(f"An unexpected error occurred: {e}")

if __name__ == "__main__":
    # Ensure the event loop is managed correctly
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Process interrupted by user.")
