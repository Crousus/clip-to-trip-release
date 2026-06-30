CONFIGS = {
    "korea": {
        "country_name": "South Korea",
        "gcs_video_folder": "processed_videos/korea",
        "video_manifest_path": "../youtube-korea-travel-downloader/downloads/korea/manifests/video_manifest_korea.json",
        "analysis_manifest_path": "analysis_manifest_korea.json",
        "mongodb_collection_places": "places_korea",
        "mongodb_collection_video_analyses": "video_analyses_korea",
    },
    "switzerland": {
        "country_name": "Switzerland",
        "gcs_video_folder": "processed_videos/switzerland",
        "video_manifest_path": "../youtube-korea-travel-downloader/downloads/switzerland/manifests/video_manifest_switzerland.json",
        "analysis_manifest_path": "analysis_manifest_switzerland.json",
        "mongodb_collection_places": "places_switzerland",
        "mongodb_collection_video_analyses": "video_analyses_switzerland",
    },
    "italy": {
        "country_name": "Italy",
        "gcs_video_folder": "processed_videos/italy",
        "video_manifest_path": "../youtube-korea-travel-downloader/downloads/italy/manifests/video_manifest_italy.json",
        "analysis_manifest_path": "analysis_manifest_italy.json",
        "mongodb_collection_places": "places_italy",
        "mongodb_collection_video_analyses": "video_analyses_italy",
    }
}

def get_config(country: str):
    """Retrieve the configuration for a specific country."""
    config = CONFIGS.get(country)
    if not config:
        raise ValueError(f"No configuration found for country: {country}")
    return config
