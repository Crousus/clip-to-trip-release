"""
Switzerland Travel Video Downloader
Downloads YouTube Shorts/Reels related to Swiss travel
"""

import os
from youtube_travel_downloader import YouTubeTravelDownloader, CountryConfig


def get_switzerland_config() -> CountryConfig:
    """Get Switzerland-specific configuration"""
    # Load hashtags from environment or use defaults
    hashtags_env = os.getenv("SWITZERLAND_HASHTAGS", "")
    if hashtags_env:
        hashtags = [tag.strip() for tag in hashtags_env.split(',') if tag.strip()]
    else:
        # Default Swiss travel hashtags
        hashtags = [
            'switzerlandtravel',
            'switzerland trip',
            'switzerland travel',
            'zurich travel',
            'geneva travel',
            'bern travel',
            'lucerne travel',
            'interlaken travel',
            'swiss alps',
            'swiss mountains',
            'swiss travel',
            'visit switzerland',
            'schweiz reisen',
            'suisse voyage',
            'svizzera viaggio',
            'zürich aktivitäten',
            'bern aktivitäten',
            'genève activités',
            'vaud activités',
            'neuchâtel activités',
            'jura activités',
            'fribourg activités',
            'solothurn aktivitäten',
            'aargau aktivitäten',
            'thurgau aktivitäten',
            'ticino attività',  # "tessin aktivitäten" in Italian
            'tessin aktivitäten',
            'graubünden aktivitäten',
            'basel aktivitäten',
        ]
    
    # Load channels from environment or use defaults
    channels_env = os.getenv("SWITZERLAND_TRAVEL_CHANNELS", "")
    if channels_env:
        travel_channels = [ch.strip() for ch in channels_env.split(',') if ch.strip()]
    else:
        travel_channels = []
    
    # Swiss keywords for filtering channel videos
    channel_filter_keywords = [
        'switzerland', 'swiss', 'zurich', 'geneva', 'bern', 'lucerne',
        'interlaken', 'zermatt', 'lausanne', 'basel', 'lugano',
        'alps', 'matterhorn', 'jungfrau', 'swiss alps',
        'schweiz', 'schwyz', 'suisse', 'svizzera'
    ]
    
    # Output directory (optional - will use downloads/switzerland/ if not specified)
    output_dir = os.getenv("SWITZERLAND_OUTPUT_DIR", None)
    
    return CountryConfig(
        country_name="Switzerland",
        hashtags=hashtags,
        travel_channels=travel_channels,
        channel_filter_keywords=channel_filter_keywords,
        output_dir=output_dir
    )


def main():
    """Main entry point for Switzerland downloader"""
    config = get_switzerland_config()
    downloader = YouTubeTravelDownloader(config)
    downloader.run()


if __name__ == "__main__":
    main()

