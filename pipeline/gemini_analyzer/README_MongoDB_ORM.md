# MongoDB ORM Integration for Travel Buddy Analyzer

This document explains how to use the MongoDB ORM integration with the Gemini video analyzer.

## Overview

The analyzer now supports storing video analysis results in MongoDB using a custom ORM layer built on top of PyMongo. This provides better data structure, querying capabilities, and integration with the existing MongoDB setup.

## Features

- **MongoDB Integration**: Store video analysis results and place data in MongoDB
- **Repository Pattern**: Clean data access layer with `PlaceRepository` and `VideoAnalysisRepository`
- **Data Conversion**: Automatic conversion between analysis results and MongoDB documents
- **Backward Compatibility**: Still supports Firestore (deprecated) and manifest-only mode
- **Error Handling**: Robust error handling with detailed logging

## Database Schema

### Collections

#### `places` Collection
Stores individual places/activities found in videos:
- `source_video_id`: Reference to source video
- `category`: Type of place (Food, Cafe, Shopping, etc.)
- `main_subject`: Primary focus of the activity
- `detailed_description`: Rich description for travelers
- `location`: Location information with type and address
- `actions`, `key_objects`: Arrays of relevant data
- `mood`, `group_size`: Experience metadata
- `accessibility`, `local_insights`: Practical information
- `google_maps_link`, `website`: External links

#### `video_analyses` Collection
Stores video analysis metadata:
- `video_id`: Unique video identifier
- `video_title`, `description`, `channel_title`: Video metadata
- `success`: Analysis success status
- `places_count`: Number of places found
- `duration`, `view_count`, `like_count`: Video statistics
- `gcs_path`: Google Cloud Storage path
- `analysis_timestamp`: When analysis was performed

## Configuration

### Environment Variables

Create a `.env` file or set these environment variables:

```env
# MongoDB Configuration
MONGO_HOST=localhost
MONGO_PORT=27017
MONGO_USERNAME=admin
MONGO_PASSWORD=password123
MONGO_DATABASE=travel_buddy

# Processing Configuration
ENABLE_MONGODB=true
ENABLE_FIRESTORE=false  # Deprecated
MAX_VIDEOS_TO_PROCESS=10
SKIP_ALREADY_PROCESSED=true
```

### Configuration Options

In `manifest_analyzer.py`, you can modify these settings:

```python
# Processing Configuration
ENABLE_MONGODB = True  # Enable MongoDB operations
ENABLE_FIRESTORE = False  # Disable Firestore (deprecated)
MAX_VIDEOS_TO_PROCESS = 10  # Limit processing
SKIP_ALREADY_PROCESSED = True  # Skip already processed videos
```

## Usage

### Running the Analyzer

1. **Start MongoDB**:
   ```bash
   cd mongodb-setup
   docker-compose up -d
   ```

2. **Install Dependencies**:
   ```bash
   pip install -r requirements_orm.txt
   ```

3. **Run the Analyzer**:
   ```bash
   python manifest_analyzer.py
   ```

### Using the ORM in Your Code

```python
from models import (
    init_database, get_database,
    PlaceRepository, VideoAnalysisRepository
)

# Initialize database
init_database()
db = get_database()

# Create repositories
place_repo = PlaceRepository(db)
video_repo = VideoAnalysisRepository(db)

# Query places
korean_places = place_repo.find_relevant_korean_places()
cafe_places = place_repo.find_by_category("Cafe")
video_places = place_repo.find_by_video_id("video123")

# Query video analyses
successful_analyses = video_repo.find_successful_analyses()
video_analysis = video_repo.find_by_video_id("video123")

# Update data
place_repo.update_like_status("place_id", True)
```

## Data Flow

1. **Video Processing**: Videos are analyzed using Gemini AI
2. **Data Conversion**: Analysis results are converted to MongoDB documents
3. **Storage**: Documents are stored in MongoDB collections
4. **Manifest**: Results are also saved to JSON manifest for backup

## Error Handling

The system includes comprehensive error handling:

- **Database Connection Errors**: Falls back to manifest-only mode
- **Document Creation Errors**: Logs errors but continues processing
- **Analysis Failures**: Stores failed analyses for debugging
- **Validation Errors**: Validates data before storage

## Monitoring

The analyzer provides detailed logging:

- Database connection status
- Document creation success/failure
- Token usage tracking
- Processing statistics
- Error details with context

## Migration from Firestore

If you're migrating from Firestore:

1. Set `ENABLE_FIRESTORE = False`
2. Set `ENABLE_MONGODB = True`
3. Update your environment variables
4. Run the analyzer - it will use MongoDB instead

## Troubleshooting

### Connection Issues
- Verify MongoDB is running: `docker-compose ps`
- Check connection string format
- Ensure credentials are correct

### Data Issues
- Check MongoDB logs: `docker-compose logs mongodb`
- Verify collection indexes
- Check data validation errors

### Performance Issues
- Monitor token usage
- Adjust `MAX_VIDEOS_TO_PROCESS`
- Check MongoDB performance metrics

## Development

### Adding New Fields

To add new fields to the schema:

1. Update the model classes in `models.py`
2. Update the conversion functions
3. Update the repository methods
4. Test with sample data

### Custom Queries

Add custom query methods to repositories:

```python
class PlaceRepository:
    def find_by_location_type(self, location_type: str):
        return list(self.collection.find({"location_type": location_type}))
    
    def find_recent_places(self, days: int = 7):
        cutoff_date = datetime.utcnow() - timedelta(days=days)
        return list(self.collection.find({"created_at": {"$gte": cutoff_date}}))
```

## Best Practices

1. **Always use repositories** for data access
2. **Handle errors gracefully** with try-catch blocks
3. **Use indexes** for frequently queried fields
4. **Monitor token usage** to control costs
5. **Backup data regularly** using MongoDB tools
6. **Test with small datasets** before full processing
