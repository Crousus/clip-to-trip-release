# Service Account Authentication Setup Guide

## Why Use Service Account?

Service account authentication is **recommended** for automated applications like this YouTube downloader because:

✅ **No User Interaction Required** - Runs automatically without login prompts  
✅ **More Secure** - Credentials are stored in a JSON file, not in environment variables  
✅ **Better for Production** - Designed for server-to-server communication  
✅ **No Token Expiration** - Unlike OAuth2 tokens, service accounts don't expire  
✅ **Higher Quotas** - Often have higher API quotas than API keys  

## Step-by-Step Setup

### 1. Create Service Account

1. **Go to Google Cloud Console**
   - Visit: https://console.cloud.google.com/
   - Select your project (or create a new one)

2. **Enable YouTube Data API v3**
   - Go to "APIs & Services" → "Library"
   - Search for "YouTube Data API v3"
   - Click "Enable"

3. **Create Service Account**
   - Go to "APIs & Services" → "Credentials"
   - Click "Create Credentials" → "Service Account"
   - Enter service account name: "youtube-downloader"
   - Click "Create and Continue"

4. **Set Permissions** (Optional)
   - Role: "Viewer" (for read-only access)
   - Click "Continue" → "Done"

5. **Create Service Account Key**
   - Go to "IAM & Admin" → "Service Accounts"
   - Click on your service account
   - Go to "Keys" tab
   - Click "Add Key" → "Create New Key"
   - Choose "JSON" format
   - Click "Create"
   - **Download the JSON file** - this is your service account credentials

### 2. Configure Service Account

1. **Place the JSON file** in your project directory:
   ```
   youtube-korea-travel-downloader/
   ├── service-account.json  ← Your downloaded file
   ├── main.py
   ├── config.py
   └── ...
   ```

2. **Set environment variable**:
   ```bash
   # Windows
   set YOUTUBE_SERVICE_ACCOUNT_FILE=service-account.json
   
   # Linux/Mac
   export YOUTUBE_SERVICE_ACCOUNT_FILE=service-account.json
   ```

3. **Or set absolute path**:
   ```bash
   set YOUTUBE_SERVICE_ACCOUNT_FILE=C:\path\to\your\service-account.json
   ```

### 3. Test Service Account

Run the authentication tester:

```bash
python test_auth.py
```

You should see:
```
✅ Service Account works!
```

## Service Account JSON File Structure

Your downloaded JSON file should look like this:

```json
{
  "type": "service_account",
  "project_id": "your-project-id",
  "private_key_id": "...",
  "private_key": "-----BEGIN PRIVATE KEY-----\n...\n-----END PRIVATE KEY-----\n",
  "client_email": "youtube-downloader@your-project.iam.gserviceaccount.com",
  "client_id": "...",
  "auth_uri": "https://accounts.google.com/o/oauth2/auth",
  "token_uri": "https://oauth2.googleapis.com/token",
  "auth_provider_x509_cert_url": "https://www.googleapis.com/oauth2/v1/certs",
  "client_x509_cert_url": "..."
}
```

## Usage Examples

### Basic Usage with Service Account

```python
from config import Config
from main import YouTubeKoreaTravelDownloader

# Set service account file path
config = Config()
config.service_account_file = "service-account.json"

# Create and run downloader
downloader = YouTubeKoreaTravelDownloader(config)
downloader.run()
```

### Using Environment Variable

```python
import os
from config import Config

# Set environment variable
os.environ['YOUTUBE_SERVICE_ACCOUNT_FILE'] = 'service-account.json'

config = Config()
downloader = YouTubeKoreaTravelDownloader(config)
downloader.run()
```

## Security Best Practices

### 🔒 **File Security**
- **Never commit** the service account JSON file to version control
- Add `service-account.json` to your `.gitignore`
- Store the file in a secure location
- Use environment variables for file paths

### 🔒 **Permissions**
- Use minimal required permissions
- Service account only needs YouTube Data API read access
- Don't grant unnecessary roles

### 🔒 **Access Control**
- Restrict service account access to specific APIs
- Monitor service account usage in Google Cloud Console
- Rotate service account keys periodically

## Troubleshooting

### Common Issues

1. **"Service account file not found"**
   - Check the file path is correct
   - Use absolute path if relative path doesn't work

2. **"Permission denied"**
   - Ensure YouTube Data API v3 is enabled
   - Check service account has proper permissions

3. **"Invalid credentials"**
   - Verify the JSON file is valid
   - Check the service account is active

### Test Commands

```bash
# Test authentication
python test_auth.py

# Run with service account
set YOUTUBE_SERVICE_ACCOUNT_FILE=service-account.json
python example_usage.py
```

## Comparison of Authentication Methods

| Method | Pros | Cons | Best For |
|--------|------|------|----------|
| **API Key** | Simple setup | Lower quotas, less secure | Quick testing |
| **OAuth2** | User-specific data | Token expiration, user interaction | User applications |
| **Service Account** | No expiration, secure, high quotas | Requires setup | **Automated applications** |

## Next Steps

1. **Create service account** following the steps above
2. **Download JSON credentials**
3. **Set environment variable**
4. **Test with** `python test_auth.py`
5. **Run downloader** with `python example_usage.py`

Service account authentication is the most robust solution for your YouTube Korea travel video downloader!

