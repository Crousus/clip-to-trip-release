# Simple YouTube Korea Travel Video Downloader - OAuth2 Setup

## Quick Setup

### 1. Install Dependencies
```bash
pip install -r simple_requirements.txt
```

### 2. Get OAuth2 Credentials

1. **Go to Google Cloud Console**
   - Visit: https://console.cloud.google.com/
   - Create/select a project

2. **Enable YouTube Data API v3**
   - Go to "APIs & Services" → "Library"
   - Search for "YouTube Data API v3"
   - Click "Enable"

3. **Create OAuth 2.0 Credentials**
   - Go to "APIs & Services" → "Credentials"
   - Click "Create Credentials" → "OAuth client ID"
   - Choose "Desktop application"
   - Click "Create"
   - **Download the JSON file** and rename it to `client_secret.json`

4. **Place the file** in your project directory:
   ```
   youtube-korea-travel-downloader/
   ├── client_secret.json  ← Your downloaded file
   ├── simple_downloader.py
   └── simple_requirements.txt
   ```

### 3. Run Downloader
```bash
python simple_downloader.py
```

## First Run

On first run, the script will:
1. Open your browser for Google authentication
2. Ask you to sign in and authorize the app
3. Save credentials to `token.pickle` for future runs
4. Start downloading Korean travel videos

## What It Does

1. **Searches** for videos using Korean travel terms
2. **Downloads** videos to `downloads/videos/` folder  
3. **Saves metadata** to `downloads/manifest.json`

## Files Created

```
downloads/
├── videos/           # Downloaded video files
└── manifest.json     # Video metadata

token.pickle          # OAuth2 credentials (auto-generated)
```

## Benefits of OAuth2

✅ **More Reliable** - Better than API keys  
✅ **Higher Quotas** - More API calls allowed  
✅ **Auto Refresh** - Tokens refresh automatically  
✅ **User Context** - Access to user-specific data if needed  

## Troubleshooting

### "client_secret.json not found"
- Download OAuth2 credentials from Google Cloud Console
- Rename to `client_secret.json`
- Place in same directory as script

### "Authentication failed"
- Delete `token.pickle` and run again
- Check internet connection
- Verify YouTube Data API v3 is enabled

### "Permission denied"
- Make sure you authorized the app during first run
- Check OAuth2 credentials are correct

That's it! Much simpler than API keys and more reliable.

