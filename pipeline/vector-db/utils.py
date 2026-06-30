import os
import uuid
from geopy.distance import geodesic
from fuzzywuzzy import fuzz

def get_location_key(place):
    """
    Extracts the most accurate location representation from a place document.
    """
    enrichment = place.get('location_enrichment', {})
    if enrichment and 'geometry' in enrichment:
        geom = enrichment['geometry']
        if 'lat' in geom and 'lng' in geom:
            return 'geometry', (geom['lat'], geom['lng'])

    if enrichment and 'google_place_id' in enrichment:
        return 'google_place_id', enrichment['google_place_id']
    
    if enrichment and 'kakao_place_id' in enrichment:
        return 'kakao_place_id', enrichment['kakao_place_id']

    # Fallback to normalized name
    if 'location' in place and 'location' in place['location']:
        return 'name', str(place['location'])
    
    return 'name', None


def is_similar_location(loc1, loc2):
    """
    Determines if two locations are similar based on distance or name.
    """
    type1, val1 = loc1
    type2, val2 = loc2

    if type1 == 'geometry' and type2 == 'geometry':
        deduplication_distance = int(os.getenv("DEDUPLICATION_DISTANCE_METERS", 50))
        distance = geodesic(val1, val2).meters
        return distance <= deduplication_distance

    if type1 in ['google_place_id', 'kakao_place_id'] and type1 == type2:
        return val1 == val2

    if type1 == 'name' and type2 == 'name':
        return fuzz.token_sort_ratio(val1, val2) > 85 # threshold for fuzzy name matching

    return False


def create_consolidated_place(place):
    """
    Creates a new consolidated place document from a raw MongoDB document.
    """
    enrichment = place.get('location_enrichment', {})
    place_id = str(uuid.uuid4())
    
    video_reference = {
        'source_video_id': place.get('source_video_id'),
        'title': place.get('source_video_title'),
        'channel': place.get('source_channel_title'),
        'description': place.get('detailed_description'),
        'actions': place.get('actions', [])
    }
    
    return {
        'id': place_id,
        'geometry': enrichment.get('geometry'),
        'place_ids': {
            'google': enrichment.get('google_place_id'),
            'kakao': enrichment.get('kakao_place_id'),
            'internal': [place['_id']]
        },
        'normalized_name': enrichment.get('name', ''),
        #'location_string': place.get('location', {}).get('location'),
        'categories': [c for c in [place.get('category')] if c is not None],
        'videos': [video_reference],
        'tags': list(set(place.get('key_objects', []) + place.get('actions', []))),
        'main_subjects': [s for s in [place.get('main_subject')] if s is not None],
        'settings': [s for s in [place.get('setting')] if s is not None],
        'websites': [w for w in [place.get('website')] if w is not None],
        'costs': [c for c in [place.get('estimated_cost')] if c is not None]
    }

def merge_place_into_consolidated(consolidated, place):
    """
    Merges a new MongoDB document into an existing consolidated place.
    """
    enrichment = place.get('location_enrichment', {})
    
    video_reference = {
        'source_video_id': place.get('source_video_id'),
        'title': place.get('source_video_title'),
        'channel': place.get('source_channel_title'),
        'description': place.get('detailed_description'),
        'actions': place.get('actions', [])
    }

    consolidated['videos'].append(video_reference)
    consolidated['place_ids']['internal'].append(place['_id'])
    
    category = place.get('category')
    if category and category not in consolidated['categories']:
        consolidated['categories'].append(category)
        
    new_tags = list(set(place.get('key_objects', []) + place.get('actions', [])))
    for tag in new_tags:
        if tag and tag not in consolidated['tags']:
            consolidated['tags'].append(tag)
            
    main_subject = place.get('main_subject')
    if main_subject and main_subject not in consolidated['main_subjects']:
        consolidated['main_subjects'].append(main_subject)

    setting = place.get('setting')
    if setting and setting not in consolidated['settings']:
        consolidated['settings'].append(setting)
        
    website = place.get('website')
    if website and website not in consolidated['websites']:
        consolidated['websites'].append(website)
        
    estimated_cost = place.get('estimated_cost')
    if estimated_cost and estimated_cost not in consolidated['costs']:
        consolidated['costs'].append(estimated_cost)
        
    if not consolidated.get('geometry') and enrichment.get('geometry'):
        consolidated['geometry'] = enrichment.get('geometry')

    return consolidated


def generate_descriptive_text(place):
    """
    Generates a descriptive string for a consolidated place for embedding.
    """
    
    name = place.get('normalized_name', '')
    categories = ', '.join(place.get('categories', []))
    tags = ', '.join(place.get('tags', []))
    subjects = ', '.join(place.get('main_subjects', []))
    settings = ', '.join(place.get('settings', []))
    
    descriptions = [v['description'] for v in place.get('videos', [])]
    avg_description = ". ".join(descriptions[:2]) # take first two descriptions
    
    text = (
        f"Name: {name}. "
        f"Categories: {categories}. "
        f"Description: {avg_description}. "
        f"It is known for: {subjects}. "
        f"Tags: {tags}. "
        f"Setting: {settings}."
    )
    
    return text
