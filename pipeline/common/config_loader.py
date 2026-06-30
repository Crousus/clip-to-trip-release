import os
from dotenv import load_dotenv
from pathlib import Path

def find_project_root(marker_file='.git'):
    """Find the project root by searching for a marker file."""
    current_path = Path.cwd()
    while current_path != current_path.parent:
        if (current_path / marker_file).exists():
            return current_path
        current_path = current_path.parent
    raise FileNotFoundError(f"Could not find project root. Marker file '{marker_file}' not found.")

def load_config():
    """
    Loads the configuration from the central .env file located in the project root.
    """
    try:
        project_root = find_project_root()
        dotenv_path = project_root / 'config.env'
        
        if not dotenv_path.exists():
            print(f"Warning: Configuration file not found at {dotenv_path}")
            print("Please create a 'config.env' file in the project root.")
            print("You can use 'config.env.example' as a template.")
            return

        load_dotenv(dotenv_path=dotenv_path)
        print(f"Configuration loaded from {dotenv_path}")

    except FileNotFoundError as e:
        print(f"Error: {e}")

# Load the configuration when this module is imported
load_config()
