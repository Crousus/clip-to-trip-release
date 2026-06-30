"""
YouTube API Authentication Helper
Helps you get the correct API key, OAuth2 token, or service account for YouTube Data API
"""

import os
from googleapiclient.discovery import build
from google.oauth2.credentials import Credentials
from google.oauth2 import service_account


def test_api_key(api_key: str):
    """Test if an API key works"""
    try:
        service = build('youtube', 'v3', developerKey=api_key)
        # Test with a simple search
        response = service.search().list(
            q='test',
            part='id',
            maxResults=1
        ).execute()
        print("✅ API Key works!")
        return True
    except Exception as e:
        print(f"❌ API Key failed: {e}")
        return False


def test_oauth2_token(token: str):
    """Test if an OAuth2 token works"""
    try:
        credentials = Credentials(token=token)
        service = build('youtube', 'v3', credentials=credentials)
        # Test with a simple search
        response = service.search().list(
            q='test',
            part='id',
            maxResults=1
        ).execute()
        print("✅ OAuth2 Token works!")
        return True
    except Exception as e:
        print(f"❌ OAuth2 Token failed: {e}")
        return False


def test_service_account(service_account_file: str):
    """Test if a service account works"""
    try:
        credentials = service_account.Credentials.from_service_account_file(
            service_account_file,
            scopes=['https://www.googleapis.com/auth/youtube.readonly']
        )
        service = build('youtube', 'v3', credentials=credentials)
        # Test with a simple search
        response = service.search().list(
            q='test',
            part='id',
            maxResults=1
        ).execute()
        print("✅ Service Account works!")
        return True
    except Exception as e:
        print(f"❌ Service Account failed: {e}")
        return False


def main():
    """Main function to test authentication"""
    print("YouTube API Authentication Tester")
    print("=" * 50)
    
    # Test API key from environment
    api_key = os.getenv('YOUTUBE_API_KEY')
    if api_key:
        print(f"\nTesting API Key: {api_key[:10]}...")
        test_api_key(api_key)
    else:
        print("\nNo YOUTUBE_API_KEY environment variable found")
    
    # Test OAuth2 token from environment
    oauth2_token = os.getenv('YOUTUBE_OAUTH2_TOKEN')
    if oauth2_token:
        print(f"\nTesting OAuth2 Token: {oauth2_token[:10]}...")
        test_oauth2_token(oauth2_token)
    else:
        print("\nNo YOUTUBE_OAUTH2_TOKEN environment variable found")
    
    # Test service account from environment
    service_account_file = os.getenv('YOUTUBE_SERVICE_ACCOUNT_FILE')
    if service_account_file:
        print(f"\nTesting Service Account: {service_account_file}")
        if os.path.exists(service_account_file):
            test_service_account(service_account_file)
        else:
            print(f"❌ Service account file not found: {service_account_file}")
    else:
        print("\nNo YOUTUBE_SERVICE_ACCOUNT_FILE environment variable found")
    
    print("\n" + "=" * 50)
    print("Authentication Methods Available:")
    print("1. API Key - Set YOUTUBE_API_KEY=your_key")
    print("2. OAuth2 Token - Set YOUTUBE_OAUTH2_TOKEN=your_token")
    print("3. Service Account - Set YOUTUBE_SERVICE_ACCOUNT_FILE=path/to/service-account.json")
    print("\nService Account is recommended for automated applications!")


if __name__ == "__main__":
    main()
