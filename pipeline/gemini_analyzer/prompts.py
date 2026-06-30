import json

# Define the response schema structure
RESPONSE_SCHEMA = {
    "type": "array",
    "items": {
        "type": "object",
        "properties": {
            "is_in_country": {"type": "boolean"},
            "is_relevant": {"type": "boolean"},
            "category": {"type": "string"},
            "food_type": {"type": "string"},
            "main_subject": {"type": "string"},
            "detailed_description": {"type": "string"},
            "actions": {
                "type": "array",
                "items": {"type": "string"}
            },
            "setting": {"type": "string"},
            "key_objects": {
                "type": "array",
                "items": {"type": "string"}
            },
            "mood": {"type": "string"},
            "group_size": {"type": "integer"},
            "location": {
                "type": "object",
                "properties": {
                    "location_type": {"type": "string"},
                    "location": {"type": "string"}
                }
            },
            "transcript": {"type": "string"},
            "transcript_en": {"type": "string"},
            "ocr_text": {"type": "string"},
            "relevant_caption": {"type": "boolean"},
            "estimated_cost": {"type": "string"},
            "recommended_time": {"type": "string"},
            "accessibility": {"type": "string"},
            "local_insights": {"type": "string"},
            "grounded_knowledge": {"type": "string"},
            "google_maps_link": {"type": "string"},
            "website": {"type": "string"}
        },
        "required": [
            "is_in_country", "is_relevant", "category", "main_subject", "detailed_description",
            "actions", "setting", "key_objects", "mood", "group_size",
            "location", "transcript", "transcript_en", "ocr_text", "relevant_caption",
            "estimated_cost", "recommended_time", "accessibility", "local_insights"
        ]
    }
}

# Define a response example for Korea
KOREA_EXAMPLE = {
    "lLqAJUA_pV8": {
        "id": "1",
        "is_in_country": True,
        "is_relevant": True,
        "category": "Cafe",
        "food_type": "Specialty coffee and pastries",
        "main_subject": "Enjoying coffee at a modern cafe",
        "detailed_description": "Discover a calm oasis in a modern cafe with large windows perfect for people-watching. They serve beautifully crafted specialty coffees that are as much a feast for the eyes as they are for the palate, making it an ideal spot to relax and recharge.",
        "actions": ["ordering", "drinking coffee", "relaxing", "people-watching"],
        "setting": "Modern minimalist cafe with large windows",
        "key_objects": ["specialty coffee", "latte art", "scones", "large picture window"],
        "mood": "Relaxing",
        "group_size": 2,
        "location": {
            "location_type": "Cafe",
            "location": "Seoul, Mapo-gu, Yeonnam-dong, 223-20, Cafe Layered"
        },
        "transcript": "N/A",
        "transcript_en": "N/A",
        "ocr_text": "Cafe Layered",
        "relevant_caption": True,
        "estimated_cost": "$$",
        "recommended_time": "Weekday afternoon",
        "accessibility": "Appears wheelchair accessible",
        "local_insights": "Located in the trendy Yeonnam-dong area, popular for its unique cafes and aesthetic.",
        "grounded_knowledge": "Yeonnam-dong is a neighborhood in Seoul's Mapo District, known for its quieter atmosphere compared to nearby Hongdae. It features a greenway called 'Yeontral Park' and is a hub for independent cafes and boutiques. Cafe Layered is a well-known chain famous for its British-style scones and vintage decor.",
        "google_maps_link": "https://www.google.com/maps/place/Cafe+Layered,+Yeonnam/...",
        "website": "https://www.instagram.com/cafe_layered/"
    }
}

# Define a response example for Switzerland
SWITZERLAND_EXAMPLE = {
    "some_video_id": {
        "id": "1",
        "is_in_country": True,
        "is_relevant": True,
        "category": "Nature",
        "food_type": "N/A",
        "main_subject": "Hiking near the Matterhorn",
        "detailed_description": "Experience breathtaking views of the iconic Matterhorn on this scenic hike. The trail winds through alpine meadows with stunning vistas of the surrounding peaks, offering a perfect adventure for nature lovers.",
        "actions": ["hiking", "sightseeing", "taking photos"],
        "setting": "Alpine trail with views of the Matterhorn",
        "key_objects": ["Matterhorn", "hiking trail", "alpine flowers"],
        "mood": "Adventurous",
        "group_size": 2,
        "location": {
            "location_type": "Hiking Trail",
            "location": "Zermatt, Switzerland"
        },
        "transcript": "N/A",
        "transcript_en": "N/A",
        "ocr_text": "Zermatt Hiking Path",
        "relevant_caption": True,
        "estimated_cost": "Free",
        "recommended_time": "Summer morning",
        "accessibility": "Not wheelchair accessible",
        "local_insights": "Start early to avoid crowds and catch the best morning light on the Matterhorn.",
        "grounded_knowledge": "The Matterhorn is one of the most famous mountains in the Alps, straddling the border between Switzerland and Italy. Zermatt is a popular resort town at its base, serving as a starting point for many hiking and skiing activities.",
        "google_maps_link": "https://www.google.com/maps/place/Matterhorn/...",
        "website": "https://www.zermatt.ch/"
    }
}

ITALY_EXAMPLE = {
    "some_video_id": {
        "id": "1",
        "is_in_country": True,
        "is_relevant": True,
        "category": "Food",
        "food_type": "Fresh Pasta",
        "main_subject": "Making fresh pasta at a cooking class in Rome",
        "detailed_description": "Learn the art of Italian cuisine by making your own fresh pasta from scratch. This hands-on cooking class in Rome offers a fun and delicious way to immerse yourself in local culture, ending with a meal you prepared yourself.",
        "actions": ["cooking", "making pasta", "eating", "learning"],
        "setting": "Cozy, well-lit kitchen for a cooking class",
        "key_objects": ["pasta dough", "rolling pin", "flour", "apron"],
        "mood": "Educational",
        "group_size": 4,
        "location": {
            "location_type": "Cooking School",
            "location": "Rome, Italy"
        },
        "transcript": "N/A",
        "transcript_en": "N/A",
        "ocr_text": "Pasta Class Rome",
        "relevant_caption": True,
        "estimated_cost": "$$$",
        "recommended_time": "Afternoon",
        "accessibility": "Varies by location",
        "local_insights": "A great way to meet other travelers and learn a skill you can take home.",
        "grounded_knowledge": "Rome is famous for its cuisine, and pasta is a staple. Traditional Roman pastas include Carbonara, Amatriciana, Cacio e Pepe, and Gricia. Many cooking schools offer classes for tourists.",
        "google_maps_link": "N/A",
        "website": "N/A"
    }
}

RESPONSE_EXAMPLES = {
    "South Korea": KOREA_EXAMPLE,
    "Switzerland": SWITZERLAND_EXAMPLE,
    "Italy": ITALY_EXAMPLE
}

def get_prompt_template(country_name: str) -> str:
    """
    Generate a country-specific prompt template for Gemini analysis.
    """
    
    prompt_template = """
        **Role:** You are a meticulous data analyst and web researcher. Your task is to extract structured information from video content for a travel database focused on activities in {country_name}.

        **Goal:** Analyze the provided video, its caption, and location data. For each distinct activity shown, generate a JSON object. Combine all objects into a single JSON list.

        ---

        ### Extraction Logic
        Follow these steps for EACH distinct activity or location featured in the video. If the video shows a list of places (e.g., "Top 5 Cafes"), create a separate JSON object for each item on the list.

        **No duplicates.** Each real-world place or activity appears at most ONCE in your output list. If the same landmark, restaurant, or activity shows up in multiple shots, recurring scenes, or is mentioned more than once, emit a single JSON object for it — never one per appearance. Two objects with the same `main_subject` (or referring to the same physical location) is an error.

        1.  **`is_in_country` (boolean):** Is the activity filmed in {country_name} or directly about an experience *in* {country_name}? Must be `true`.
        2.  **`is_relevant` (boolean):** Is the video showing a place/activity where one can go? If not it is not relevant, stop the analysis (I.e. culturual tips/general tips/hacks/etc are not relevant, how to save money is also not relevant). right here and set this to `false`.
        3.  **`category` (string):** Classify the activity. Use one of: "Food", "Cafe", "Shopping", "Cultural Experience", "Nature", "Nightlife", "Entertainment", "Accommodation".
        4.  **`main_subject` (string):** What is the single, primary focus? Examples: "Eating Ganjang Gejang", "Hiking Seoraksan National Park", "Exploring Hongdae's vintage shops".
        5.  **`food_type` (string):** If 'Food', describe the cuisine (e.g., "Traditional Korean Royal Cuisine"). Otherwise, use "N/A".
        6.  **`detailed_description` (string):** Write a vivid, second-person description for a traveler. Focus on the experience, atmosphere, and sensory details. *Do not* mention the video.
        7.  **`actions` (array of strings):** List key actions people are performing (e.g., "eating", "hiking", "shopping").
        8.  **`setting` (string):** Describe the immediate environment (e.g., "Cozy traditional hanok restaurant", "Lively street with neon signs").
        9.  **`key_objects` (array of strings):** List significant objects or landmarks (e.g., "Gyeongbok Palace", "N Seoul Tower").
        10. **`mood` (string):** What is the overall vibe? (e.g., "Energetic", "Relaxing", "Cozy").
        11. **`group_size` (integer):** Ideal group size? (e.g., 1 for solo, 2 for couple). Use -1 if irrelevant.
        12. **`location` (object):**
            *   **`location_type` (string):** "Restaurant", "Cafe", "Shop", "Park", "Museum", "Neighborhood".
            *   **`location` (string):** The most specific name and address possible (e.g., "Seoul, Jung-gu, Myeongdong-gil, 74, Onion Anguk"). Use "N/A" if unidentifiable.
        13. **`transcript` & `transcript_en` (strings):** Transcribe any speech. Provide English translation if needed. Use "N/A" if no speech.
        14. **`ocr_text` (string):** Extract and concatenate all relevant visible text (from signs, menus). Use "N/A" if none.
        15. **`relevant_caption` (boolean):** Is the user-provided `caption` informative and related to the video?
        16. **`estimated_cost` (string):** Infer cost: "Free", "$" (Budget), "$$" (Mid-range), "$$$" (Expensive). Use "N/A" if unknown.
        17. **`recommended_time` (string):** Suggest the best time to visit (e.g., "Weekday afternoon", "Spring season"). Use "N/A" if no clear recommendation.
        18. **`accessibility` (string):** Note any visible accessibility features (e.g., "Appears wheelchair accessible", "Stairs only"). Use "N/A" if not observable.
        19. **`local_insights` (string):** Provide "insider tips" implied in the video (e.g., "Known for long queues, arrive early"). Use "N/A" if none.
        20. **`grounded_knowledge` (string):** Provide verifiable, factual information about the subject using your external knowledge (e.g., history, cultural significance). Do not include opinions. Use "N/A" if no facts can be found.
        21. **`google_maps_link` (string):** If the location is a specific business or landmark, search for and provide the full Google Maps URL. Use "N/A" if not applicable or not found.
        22. **`website` (string):** If the location or subject has an official website, search for and provide the full URL. Use "N/A" if none exists.

        ---

        ### Example
        **Input Context:** A video shows a person entering a modern cafe in Seoul, ordering coffee with unique foam art, and sitting by a large window overlooking a street. The caption says "My favorite quiet spot in Yeonnam-dong! #seoulcafe". OCR detects the name "Cafe Layered" on the door.

        **Expected JSON Object:**
        {RESPONSE_SCHEMA}

        Example:
        {RESPONSE_EXAMPLE}

        **Additional Context:**
        Title: {title}
        Description: {description}
        Channel: {channel_title}
    """
    return prompt_template

def get_formatted_prompt(country_name: str, title: str, description: str, channel_title: str) -> str:
    """
    Get the fully formatted prompt with video-specific details.
    """
    prompt_template = get_prompt_template(country_name)
    response_example = RESPONSE_EXAMPLES.get(country_name, KOREA_EXAMPLE)  # Default to Korea
    return prompt_template.format(
        country_name=country_name,
        RESPONSE_SCHEMA=json.dumps(RESPONSE_SCHEMA, indent=2),
        RESPONSE_EXAMPLE=json.dumps(response_example, indent=2),
        title=title,
        description=description,
        channel_title=channel_title
    )
