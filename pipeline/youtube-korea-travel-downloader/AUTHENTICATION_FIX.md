# YouTube API Authentication Fix

## The Issue

The error you're seeing indicates that the token you're using appears to be an OAuth2 token, but the code is trying to use it as an API key. The YouTube Data API has different authentication methods:

1. **API Key** - For public data access (search, video details)
2. **OAuth2** - For user-specific data (user's playlists, private videos)

## Quick Fix Options

### Option 1: Use OAuth2 Token (Recommended for your case)

Since you have what appears to be an OAuth2 token, let's use it properly:

```bash
# Set the OAuth2 token as environment variable
set YOUTUBE_OAUTH2_TOKEN=AQ.Ab8RN6J1wjqhJ3hgo_adGqf8OXZZtWqGN7qUAjQLxbzMc74WmwAQ.Ab8RN6J1wjqhJ3hgo_adGqf8OXZZtWqGN7qUAjQLxbzMc74Wmw
```

### Option 2: Get a Proper API Key

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Create/select a project
3. Enable YouTube Data API v3
4. Create credentials → API Key
5. Use that API key instead

## Test Your Authentication

Run the authentication tester:

```bash
python test_auth.py
```

This will tell you which authentication method works with your current setup.

## Updated Code

I've updated the code to support both authentication methods:

- **API Key**: Uses `developerKey` parameter
- **OAuth2 Token**: Uses `credentials` parameter

The code will automatically detect which method to use based on what's available in your environment variables.

## Environment Variables

Set one of these:

```bash
# For API Key
set YOUTUBE_API_KEY=your_api_key_here

# For OAuth2 Token  
set YOUTUBE_OAUTH2_TOKEN=your_oauth2_token_here
```

## Next Steps

1. Run `python test_auth.py` to test your current setup
2. If it fails, get a proper API key from Google Cloud Console
3. Set the appropriate environment variable
4. Run `python example_usage.py` again

The authentication error should be resolved once you have the correct credentials set up!
