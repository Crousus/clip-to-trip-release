# new-location-agent/config.py

COUNTRIES_CONFIG = {
    "korea": {
        "name": "South Korea",
        "collection_places": "places",
        "geocoders": ["google", "kakao"],
        "language_hint": "Korean",
        "region_code": "KR"
    },
    "switzerland": {
        "name": "Switzerland",
        "collection_places": "places_switzerland",
        "geocoders": ["google"],
        "language_hint": "German, French, or Italian",
        "region_code": "CH"
    },
    "italy": {
        "name": "Italy",
        "collection_places": "places_italy",
        "geocoders": ["google"],
        "language_hint": "Italian",
        "region_code": "IT"
    }
}

def get_country_config(country_code: str):
    """
    Retrieves the configuration for a given country code.
    
    Args:
        country_code: The country code (e.g., 'korea').
    
    Returns:
        The configuration dictionary for the country.
        
    Raises:
        ValueError: If the country code is invalid.
    """
    config = COUNTRIES_CONFIG.get(country_code)
    if not config:
        raise ValueError(f"Invalid country code '{country_code}'. Please choose from {list(COUNTRIES_CONFIG.keys())}.")
    return config
