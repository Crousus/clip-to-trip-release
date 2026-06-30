import os
import googlemaps
from functools import lru_cache
from pymongo import MongoClient
from google.oauth2 import service_account
from google.cloud import storage, firestore, tasks_v2, aiplatform
import vertexai

# Ensure config is loaded before any client is created
from . import config_loader

# Global clients to ensure they are singletons
_db_client = None
_storage_client = None
_vertexai_initialized = False
_google_maps_client = None

class AppClients:
    """A singleton class to manage all external service clients."""

    _mongodb_client = None
    _mongodb_db = None
    _storage_client = None
    _firestore_client = None
    _cloud_tasks_client = None

    @classmethod
    def get_mongodb_database(cls):
        if cls._mongodb_client is None:
            mongodb_uri = os.getenv("MONGODB_URI")
            if not mongodb_uri:
                raise ValueError("MONGODB_URI not set in the environment.")
            
            print(f"Connecting to MongoDB at: {mongodb_uri.split('@')[-1]}")
            cls._mongodb_client = MongoClient(mongodb_uri)
            
            # Extract database name from URI
            db_name = mongodb_uri.split('/')[-1].split('?')[0]
            cls._mongodb_db = cls._mongodb_client[db_name]
            print(f"MongoDB client initialized for database: '{db_name}'")
        return cls._mongodb_db

    @classmethod
    @lru_cache(maxsize=None)
    def _get_gcp_credentials(cls, credentials_env_var):
        """Internal helper to load GCP credentials from a file path in an env var."""
        credentials_path = os.getenv(credentials_env_var)
        if not credentials_path or not os.path.exists(credentials_path):
            raise FileNotFoundError(f"Credential file not found. Set {credentials_env_var} to a valid path.")
        
        # Add cloud-platform scope for broad access
        scopes = ['https://www.googleapis.com/auth/cloud-platform']
        return service_account.Credentials.from_service_account_file(credentials_path, scopes=scopes)

    @classmethod
    def get_storage_client(cls):
        if cls._storage_client is None:
            credentials = cls._get_gcp_credentials("GOOGLE_APPLICATION_CREDENTIALS")
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
            cls._storage_client = storage.Client(credentials=credentials, project=project_id)
            print("Google Cloud Storage client initialized.")
        return cls._storage_client

    @classmethod
    def get_firestore_client(cls):
        if cls._firestore_client is None:
            credentials = cls._get_gcp_credentials("GOOGLE_APPLICATION_CREDENTIALS")
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
            cls._firestore_client = firestore.Client(credentials=credentials, project=project_id)
            print("Firestore client initialized.")
        return cls._firestore_client
    
    @classmethod
    def init_vertexai(cls):
        """Initializes the Vertex AI SDK."""
        try:
            credentials = cls._get_gcp_credentials("GOOGLE_APPLICATION_CREDENTIALS") # Often storage creds are used for Vertex
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
            location = os.getenv("GOOGLE_CLOUD_LOCATION")
            
            vertexai.init(project=project_id, location=location, credentials=credentials)
            print(f"Vertex AI initialized for project '{project_id}' in '{location}'.")
        except Exception as e:
            print(f"Error initializing Vertex AI: {e}")
            raise

    @classmethod
    def get_cloud_tasks_client(cls):
        if cls._cloud_tasks_client is None:
            # Cloud Tasks client often uses application default credentials
            cls._cloud_tasks_client = tasks_v2.CloudTasksClient()
            print("Cloud Tasks client initialized.")
        return cls._cloud_tasks_client

# Helper functions for easier access
def get_db():
    """Initializes and returns a MongoDB client."""
    global _db_client
    if _db_client is None:
        try:
            mongodb_uri = os.getenv("MONGODB_URI")
            if not mongodb_uri:
                raise ValueError("MONGODB_URI not found in environment variables.")
            
            _db_client = MongoClient(mongodb_uri)
            
            # Extract database name from URI to use in the log message
            db_name = mongodb_uri.split('/')[-1].split('?')[0]
            print(f"MongoDB client initialized for database: '{db_name}'")
            
            # The database to be used can be accessed via the client, e.g., _db_client[db_name]
            # For simplicity, we return the client and let the caller select the database.
            # However, since most of your services use one DB, we can return the specific DB client.
            return _db_client[db_name]

        except Exception as e:
            print(f"Failed to initialize MongoDB client: {e}")
            raise
    
    # If client is already initialized, just return the database
    db_name = os.getenv("MONGODB_URI").split('/')[-1].split('?')[0]
    return _db_client[db_name]

def get_storage():
    """Initializes and returns a Google Cloud Storage client."""
    global _storage_client
    if _storage_client is None:
        try:
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
            if not project_id:
                raise ValueError("GOOGLE_CLOUD_PROJECT not found in environment variables.")
            
            _storage_client = storage.Client(project=project_id)
            print("Google Cloud Storage client initialized.")
        except Exception as e:
            print(f"Failed to initialize Google Cloud Storage client: {e}")
            raise
    return _storage_client

def get_firestore():
    return AppClients.get_firestore_client()
    
def get_cloud_tasks():
    return AppClients.get_cloud_tasks_client()

def initialize_vertexai(location=None):
    """Initializes Vertex AI for the project."""
    global _vertexai_initialized
    if not _vertexai_initialized:
        try:
            project_id = os.getenv("GOOGLE_CLOUD_PROJECT")
            if not location:
                location = os.getenv("GOOGLE_CLOUD_LOCATION")
            
            if not project_id or not location:
                raise ValueError("GOOGLE_CLOUD_PROJECT and GOOGLE_CLOUD_LOCATION must be set.")
            
            aiplatform.init(project=project_id, location=location)
            print(f"Vertex AI initialized for project '{project_id}' in '{location}'.")
            _vertexai_initialized = True
        except Exception as e:
            print(f"Failed to initialize Vertex AI: {e}")
            raise

def get_google_maps_client():
    """Initializes and returns a Google Maps client."""
    global _google_maps_client
    if _google_maps_client is None:
        try:
            api_key = os.getenv("GOOGLE_API_KEY_PLACES")
            if not api_key:
                raise ValueError("GOOGLE_API_KEY_PLACES not found in environment variables.")
            
            _google_maps_client = googlemaps.Client(key=api_key)
            print("Google Maps client initialized.")
        except Exception as e:
            print(f"Failed to initialize Google Maps client: {e}")
            raise
    return _google_maps_client

def close_database():
    """Closes the MongoDB connection if it's open."""
    global _db_client
    if _db_client:
        _db_client.close()
        _db_client = None
        print("MongoDB connection closed.")
