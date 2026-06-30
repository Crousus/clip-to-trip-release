"""
This file contains the main entry point for the consolidation service.
It initializes the necessary clients and runs the main processing loop.
"""
import os
import sys
import time

from dotenv import load_dotenv
from consolidation_service import ConsolidationService

# Add the project root to the system path to ensure correct module resolution
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

# Load configuration from environment variables
PROCESSING_DELAY_SECONDS = int(os.getenv("PROCESSING_DELAY_SECONDS", 5))

load_dotenv(dotenv_path='./.env')

def main_loop():
    """
    The main processing loop for the consolidation service.
    """
    print("🚀 Starting Consolidation Service...")

    try:
        service = ConsolidationService()
    except Exception as e:
        print(f"❌ Critical error during initialization: {e}")
        return

    try:
        while True:
            print("\n" + "="*50)
            print("Looking for new places to process...")
            
            service.process_batch()
            
            print(f"Batch finished. Waiting for {PROCESSING_DELAY_SECONDS} seconds...")
            time.sleep(PROCESSING_DELAY_SECONDS)

    except KeyboardInterrupt:
        print("\nGracefully shutting down...")
    finally:
        service.shutdown()
        print("Service shut down.")

if __name__ == "__main__":
    main_loop()
