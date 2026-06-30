# YouTube Korea Travel Video Downloader - API Setup Guide

## YouTube Data API Setup

This project now uses the YouTube Data API v3 for searching videos, which is more reliable and efficient than web scraping.

### Step 1: Get YouTube Data API Key

1. **Go to Google Cloud Console**
   - Visit: https://console.cloud.google.com/

2. **Create a New Project** (or select existing)
   - Click "Select a project" → "New Project"
   - Enter project name: "YouTube Korea Travel Downloader"
   - Click "Create"

3. **Enable YouTube Data API v3**
   - Go to "APIs & Services" → "Library"
   - Search for "YouTube Data API v3"
   - Click on it and press "Enable"

4. **Create API Credentials**
   - Go to "APIs & Services" → "Credentials"
   - Click "Create Credentials" → "API Key"
   - Copy the generated API key

### Step 2: Configure API Key

#### Option A: Environment Variable (Recommended)
```bash
# Windows
set YOUTUBE_API_KEY=your_api_key_here

# Linux/Mac
export YOUTUBE_API_KEY=your_api_key_here
```

#### Option B: Direct Configuration
```python
from config import Config

config = Config()
config.set_api_key("your_api_key_here")
```

### Step 3: API Quotas and Limits

- **Free Tier**: 10,000 units per day
- **Search**: 100 units per request
- **Video Details**: 1 unit per request
- **Default**: ~100 searches per day (with video details)

### Step 4: Test API Connection

```python
from config import Config
from main import YouTubeKoreaTravelDownloader

# Test configuration
config = Config()
config.set_api_key("your_api_key_here")

# Validate
if config.validate_config():
    print("API key is valid!")
    
    # Test with minimal search
    downloader = YouTubeKoreaTravelDownloader(config)
    downloader.setup_youtube_service()
    print("YouTube API service initialized successfully!")
else:
    print("API key validation failed!")
```

## Usage Examples

### Basic Usage
```python
from main import YouTubeKoreaTravelDownloader
from config import Config

config = Config()
config.set_api_key("your_api_key_here")

downloader = YouTubeKoreaTravelDownloader(config)
downloader.run()
```

### Custom Search Queries
```python
config = Config()
config.hashtags = [
    "korea travel vlog",
    "seoul street food",
    "busan beach",
    "jeju island tour"
]
```

### With Proxy
```python
config = Config()
config.set_api_key("your_api_key_here")
config.set_proxy("http://proxy-server:port")
```

## API Benefits

✅ **More Reliable**: No web scraping, uses official API  
✅ **Better Metadata**: Rich video information  
✅ **Rate Limiting**: Built-in quota management  
✅ **No Browser Required**: Pure Python implementation  
✅ **Better Performance**: Faster than Selenium  
✅ **Structured Data**: Clean JSON responses  

## Troubleshooting

### Common Issues

1. **"API key not set"**
   - Set YOUTUBE_API_KEY environment variable
   - Or use config.set_api_key()

2. **"Quota exceeded"**
   - Wait for daily quota reset
   - Reduce max_results_per_search
   - Use fewer search queries

3. **"API key invalid"**
   - Check API key is correct
   - Ensure YouTube Data API v3 is enabled
   - Verify project billing is set up

### API Quota Management

```python
# Reduce API usage
config.max_results_per_search = 10  # Instead of 50
config.max_videos_per_hashtag = 5   # Instead of 20
```

## Security Notes

- **Never commit API keys** to version control
- **Use environment variables** for production
- **Restrict API key** to specific IPs if possible
- **Monitor usage** in Google Cloud Console
