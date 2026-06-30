COUNTRIES_CONFIG = {
    "switzerland": {
        "name": "Switzerland",
        "collection_places": "places_switzerland",
        "gcs_image_folder": "images/switzerland"
    },
    "italy": {
        "name": "Italy",
        "collection_places": "places_italy",
        "gcs_image_folder": "images/italy"
    }
}

def get_country_config(country_code: str):
    """
    Retrieves the configuration for a given country code.
    """
    config = COUNTRIES_CONFIG.get(country_code)
    if not config:
        raise ValueError(f"Invalid country code '{country_code}'. Please choose from {list(COUNTRIES_CONFIG.keys())}.")
    return config
