from youtube_travel_downloader import YouTubeTravelDownloader, CountryConfig

ITALY_CONFIG = CountryConfig(
    country_name="Italy",
    hashtags=[
        "rome travel", "roma viaggio", "visit rome", "visitare roma",
        "rome vlog", "roma vlog", "naples travel", "napoli viaggio",
        "visit naples", "visitare napoli", "naples vlog", "napoli vlog",
        "things to do in rome", "cosa fare a roma", "things to do in naples", "cosa fare a napoli"
    ],
    travel_channels=[
        # Add relevant YouTube channel IDs here, e.g., 'UCfDk-xnl-t3-2A4p7yW3k6A'
    ],
    channel_filter_keywords=["napoli", "rome"]
)


if __name__ == "__main__":
    """
    Main execution point for downloading Italy travel videos.
    """
    downloader = YouTubeTravelDownloader(ITALY_CONFIG)
    downloader.run()
