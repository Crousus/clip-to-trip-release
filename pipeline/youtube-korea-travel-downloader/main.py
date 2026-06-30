"""
YouTube Korea Travel Video Downloader (Backward Compatibility)
This module is maintained for backward compatibility.
For new code, use korea_downloader.py or switzerland_downloader.py directly.
"""

import warnings
from youtube_travel_downloader import YouTubeTravelDownloader
from korea_downloader import get_korea_config


class YouTubeKoreaTravelDownloader:
    """
    Backward compatibility wrapper for YouTubeKoreaTravelDownloader.
    
    This class wraps the new generic YouTubeTravelDownloader with Korea-specific configuration.
    For new code, use korea_downloader.py directly.
    """
    
    def __init__(self, config=None):
        """
        Initialize with Korea configuration.
        
        Args:
            config: Optional config object (ignored for backward compatibility)
        """
        warnings.warn(
            "YouTubeKoreaTravelDownloader is deprecated. Use korea_downloader.py instead.",
            DeprecationWarning,
            stacklevel=2
        )
        # Create Korea config and initialize the generic downloader
        country_config = get_korea_config()
        self._downloader = YouTubeTravelDownloader(country_config)
        
        # Expose important attributes for backward compatibility
        self.output_dir = self._downloader.output_dir
        self.logger = self._downloader.logger
        self.manifest_manager = self._downloader.manifest_manager
        self.video_processor = self._downloader.video_processor
        self.progress_manager = self._downloader.progress_manager
        self.gcs_uploader = self._downloader.gcs_uploader
        self.youtube_service = self._downloader.youtube_service
    
    def __getattr__(self, name):
        """Delegate all other attributes to the underlying downloader"""
        return getattr(self._downloader, name)


def main():
    """Main entry point - delegates to korea_downloader for backward compatibility"""
    warnings.warn(
        "main.py is deprecated. Use 'python korea_downloader.py' or 'python switzerland_downloader.py' instead.",
        DeprecationWarning,
        stacklevel=2
    )
    from korea_downloader import main as korea_main
    korea_main()


if __name__ == "__main__":
    main()