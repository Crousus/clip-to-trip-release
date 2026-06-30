"""
Korea Travel Video Downloader
Downloads YouTube Shorts/Reels related to Korean travel
"""

import os
from youtube_travel_downloader import YouTubeTravelDownloader, CountryConfig


def get_korea_config() -> CountryConfig:
    """Get Korea-specific configuration"""
    # Load hashtags from environment or use defaults
    hashtags_env = os.getenv("KOREA_HASHTAGS", "")
    if hashtags_env:
        hashtags = [tag.strip() for tag in hashtags_env.split(',') if tag.strip()]
    else:
        # Default Korean travel hashtags
        hashtags = [
            'koreatravel',
            'seoultravel',
            'busantravel',
            'jejutravel',
            'korea trip',
            'korea travel',
            'seoul travel',
            'busan travel',
            'jeju travel',
            'korean food',
            'korean culture',
            'visit korea',
            '한국여행',
            '서울여행',
            '부산여행',
            '제주여행'
        ]
    
    # Load channels from environment or use defaults
    channels_env = os.getenv("KOREA_TRAVEL_CHANNELS", "")
    if channels_env:
        travel_channels = [ch.strip() for ch in channels_env.split(',') if ch.strip()]
    else:
        travel_channels = []
    
    # Korean keywords for filtering channel videos
    channel_filter_keywords = [
        'korea', 'korean', 'seoul', 'busan', 'jeju',
        '한국', '서울', '부산', '제주', '인천', '대구',
        'gyeongju', 'jeonju', 'gangneung'
    ]
    
    # Output directory (optional - will use downloads/korea/ if not specified)
    output_dir = os.getenv("KOREA_OUTPUT_DIR", None)
    
    return CountryConfig(
        country_name="Korea",
        hashtags=hashtags,
        travel_channels=travel_channels,
        channel_filter_keywords=channel_filter_keywords,
        output_dir=output_dir
    )


def main():
    """Main entry point for Korea downloader"""
    config = get_korea_config()
    downloader = YouTubeTravelDownloader(config)
    downloader.run()


if __name__ == "__main__":
    main()

