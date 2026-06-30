import os
import sys
import requests
import time
from typing import Dict, Any, List, Optional
from bson import ObjectId
from selenium import webdriver
from selenium.webdriver.chrome.service import Service
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC
from selenium.common.exceptions import TimeoutException, NoSuchElementException
import dotenv

# Add the project root to the system path
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from common.clients import get_db, get_storage

# Load environment variables
dotenv.load_dotenv()

# Configuration
BATCH_SIZE = int(os.getenv("BATCH_SIZE", 10))
GCS_BUCKET_NAME = os.getenv("GCS_BUCKET_NAME")
GCS_IMAGE_FOLDER = os.getenv("GCS_IMAGE_FOLDER", "images")

if not GCS_BUCKET_NAME:
    raise ValueError("GCS_BUCKET_NAME environment variable must be set")

def upload_image_to_storage(image_url: str, bucket, destination_blob_name: str) -> Optional[str]:
    """Downloads an image from a URL and uploads it to GCS."""
    try:
        response = requests.get(image_url, stream=True, timeout=20)
        response.raise_for_status()  # Raise an exception for bad status codes

        # Ensure content type is image
        content_type = response.headers.get('content-type')
        if not content_type or not content_type.startswith('image/'):
            print(f"Skipping upload for {image_url}, not an image (type: {content_type})")
            return None

        # Build full blob path with GCS_IMAGE_FOLDER if set
        if GCS_IMAGE_FOLDER:
            full_blob_path = f"{GCS_IMAGE_FOLDER}/{destination_blob_name}"
        else:
            full_blob_path = destination_blob_name

        # Upload image data directly
        blob = bucket.blob(full_blob_path)
        blob.upload_from_string(response.content, content_type=content_type)

        # Return the GCS URI
        gcs_uri = f"gs://{bucket.name}/{full_blob_path}"
        print(f"Successfully uploaded {image_url} to {gcs_uri}")
        return gcs_uri

    except requests.exceptions.RequestException as e:
        print(f"Error downloading image {image_url}: {str(e)}")
    except Exception as e:
        print(f"Error uploading image {image_url} to {destination_blob_name}: {str(e)}")
    return None

def extract_place_details(driver):
    """Extract all relevant details from the Kakao Maps place page."""
    details = {}
    
    try:
        # Wait for the main content to load
        WebDriverWait(driver, 10).until(
            EC.presence_of_element_located((By.CLASS_NAME, "content-article"))
        )
        
        # Extract rating
        try:
            rating_elem = driver.find_element(By.CSS_SELECTOR, "span.num_star")
            if rating_elem:
                details['rating'] = rating_elem.text.strip()
        except NoSuchElementException:
            print("Rating not found")
        
        # Extract review count
        try:
            review_elem = driver.find_element(By.CSS_SELECTOR, "a.link_review span.info_num")
            if review_elem:
                details['review_count'] = review_elem.text.strip()
        except NoSuchElementException:
            print("Review count not found")
        
        
        # Extract URL if available
        try:
            url_elem = driver.find_element(By.CSS_SELECTOR, "a.link_detail")
            if url_elem:
                details['url'] = url_elem.get_attribute('href')
        except NoSuchElementException:
            print("URL not found")
        
        # Extract address (example, might need adjustment based on actual HTML)
        try:
            address_elem = driver.find_element(By.CSS_SELECTOR, ".txt_address") # Adjust selector if needed
            if address_elem:
                details['address'] = address_elem.text.strip()
        except NoSuchElementException:
            print("Address not found")
        
    except Exception as e:
        print(f"Error extracting details: {str(e)}")
    
    return details

def create_chrome_driver():
    """Creates and returns a Chrome WebDriver instance."""
    # Set up Chrome options
    chrome_options = Options()
    chrome_options.add_argument('--no-sandbox')
    chrome_options.add_argument('--disable-dev-shm-usage')
    chrome_options.add_argument('--disable-gpu')
    chrome_options.add_argument('--window-size=1920,1080')
    chrome_options.add_argument('--disable-blink-features=AutomationControlled')
    chrome_options.add_experimental_option('excludeSwitches', ['enable-automation'])
    chrome_options.add_experimental_option('useAutomationExtension', False)
    
    # Initialize the driver with local ChromeDriver
    service = Service(executable_path="./chromedriver")
    driver = webdriver.Chrome(service=service, options=chrome_options)
    driver.set_page_load_timeout(30)  # Set page load timeout
    return driver

def scrape_kakao_place(driver, place_id: str):
    """Scrape a Kakao Maps place page using an existing Selenium driver."""
    # First load the basic page to get details
    base_url = f'https://place.map.kakao.com/{place_id}'
    
    try:
        # First load the main page to get place details
        driver.get(base_url)
        time.sleep(5)  # Give JavaScript time to render
        
        # Extract basic details from the main page
        place_details = extract_place_details(driver)
        
        # Now load the photo slider page for high quality images
        photo_url = f'{base_url}#photoList?type=all&pidx=0'
        driver.get(photo_url)
        time.sleep(5)  # Give JavaScript time to render the photo slider
        
        # Return the details
        return place_details
    except Exception as e:
        print(f"Error scraping place ID {place_id}: {str(e)}")
        return None

def get_unprocessed_places(db, batch_size: int) -> List[Dict[str, Any]]:
    """Fetches a batch of places that have been enriched but don't have images retrieved."""
    query = {
        "$and": [
            {"location_enrichment.kakao_place_id": {"$exists": True}},
            {"location_enrichment.kakao_place_id": {"$ne": None}},
            {"location_enrichment.kakao_place_id": {"$ne": ""}},
            {"location_enrichment.kakao_place_id": {"$type": ["string", "number"]}}
        ],
        "images_retrieved": {"$ne": True}
    }
    try:
        return list(db.places.find(query).limit(batch_size))
    except Exception as e:
        print(f"Error fetching unprocessed places: {e}")
        return []

def get_next_image_number(bucket, kakao_place_id: str) -> int:
    """Get the next image number by checking existing blobs in the kakao place folder."""
    try:
        # Build prefix with GCS_IMAGE_FOLDER if set
        if GCS_IMAGE_FOLDER:
            prefix = f"{GCS_IMAGE_FOLDER}/{kakao_place_id}/image_"
        else:
            prefix = f"{kakao_place_id}/image_"
        
        # List all blobs in the kakao place folder
        blobs = list(bucket.list_blobs(prefix=prefix))
        if not blobs:
            return 1
        
        # Extract numbers from existing image files
        numbers = []
        for blob in blobs:
            name = blob.name
            # Extract number from "kakao_place_id/image_N.jpg"
            if "/image_" in name and ".jpg" in name:
                try:
                    num_str = name.split("/image_")[1].split(".jpg")[0]
                    numbers.append(int(num_str))
                except (ValueError, IndexError):
                    continue
        
        # Return the next number after the highest existing number
        return max(numbers) + 1 if numbers else 1
    except Exception as e:
        print(f"Error checking existing images for kakao place {kakao_place_id}: {e}")
        return 1

def update_place_with_images_retrieved(db, place_id: ObjectId, place_details: Dict[str, Any]):
    """Updates a place document with the images_retrieved flag and place details in location_enrichment."""
    # Prepare updates for location_enrichment
    enrichment_updates = {}
    
    # Add rating if present
    if place_details.get('rating'):
        enrichment_updates['location_enrichment.rating'] = place_details['rating']
    
    # Add review_count if present
    if place_details.get('review_count'):
        enrichment_updates['location_enrichment.review_count'] = place_details['review_count']
    
    # Add address if present
    if place_details.get('address'):
        enrichment_updates['location_enrichment.address'] = place_details['address']
    
    # Add URL if present
    if place_details.get('url'):
        enrichment_updates['location_enrichment.url'] = place_details['url']
    
    # Build update query
    update_query = {"$set": {"images_retrieved": True}}
    if enrichment_updates:
        update_query["$set"].update(enrichment_updates)
    
    try:
        result = db.places.update_one({"_id": place_id}, update_query)
        if result.modified_count > 0:
            print(f"✅ Successfully marked place {place_id} as images_retrieved and updated location_enrichment.")
        else:
            print(f"⚠️ Could not find place {place_id} to update.")
    except Exception as e:
        print(f"❌ Error updating place {place_id}: {e}")

def main():
    """
    Main processing loop for retrieving images from Kakao place pages.
    """
    print("🚀 Starting Kakao Image Retriever...")
    
    try:
        db = get_db()
        storage_client = get_storage()
        storage_bucket = storage_client.bucket(GCS_BUCKET_NAME)
        print(f"✅ Connected to MongoDB and GCS bucket: {GCS_BUCKET_NAME}")
    except Exception as e:
        print(f"❌ Critical error during initialization: {e}")
        sys.exit(1)

    processed_count = 0
    error_count = 0
    
    # Initialize Chrome driver once for reuse
    driver = None
    try:
        print("🔧 Initializing Chrome driver...")
        driver = create_chrome_driver()
        print("✅ Chrome driver initialized.")
    except Exception as e:
        print(f"❌ Failed to initialize Chrome driver: {e}")
        sys.exit(1)

    try:
        while True:
            print("\n" + "="*50)
            print("Looking for places with kakao_place_id to process...")
            
            # Fetch a batch of unprocessed documents
            unprocessed_places = get_unprocessed_places(db, BATCH_SIZE)
            
            if not unprocessed_places:
                print("No unprocessed places found. Waiting 60 seconds...")
                time.sleep(60)
                continue

            print(f"Found {len(unprocessed_places)} places to process.")
            
            # Process each document
            for place in unprocessed_places:
                place_id = place['_id']
                place_doc_id = str(place_id)
                
                # Extract kakao_place_id from location_enrichment
                location_enrichment = place.get('location_enrichment', {})
                kakao_place_id = location_enrichment.get('kakao_place_id')
                
                if not kakao_place_id:
                    print(f"⚠️ Skipping place {place_doc_id}: Missing kakao_place_id in location_enrichment.")
                    error_count += 1
                    continue
                
                # Use main_subject for logging
                place_name_log = place.get('main_subject', place_doc_id)
                source_video_id = place.get('source_video_id', 'N/A')  # Keep for logging only
                
                print(f"\n🔄 Processing {place_name_log} (Place ID: {place_doc_id}, Video ID: {source_video_id}, Kakao Place ID: {kakao_place_id})...")
                
                # Check if driver is still valid, recreate if necessary
                if driver is None:
                    print("⚠️ Driver not initialized. Creating driver...")
                    try:
                        driver = create_chrome_driver()
                        print("✅ Chrome driver created.")
                    except Exception as e:
                        print(f"❌ Failed to create Chrome driver: {e}")
                        error_count += 1
                        continue
                else:
                    try:
                        # Try to get current URL to check if driver is still alive
                        driver.current_url
                    except Exception:
                        print("⚠️ Driver session expired. Recreating driver...")
                        try:
                            driver.quit()
                        except:
                            pass
                        try:
                            driver = create_chrome_driver()
                            print("✅ Chrome driver recreated.")
                        except Exception as e:
                            print(f"❌ Failed to recreate Chrome driver: {e}")
                            error_count += 1
                            driver = None
                            continue
                
                # Scrape the page using existing driver
                place_details = scrape_kakao_place(driver, kakao_place_id)
                
                # Ensure place_details is a dict even if scraping failed partially
                if place_details is None:
                    place_details = {}
                
                try:
                    # --- Extract and Upload Images ---
                    image_gcs_uris = []
                    try:
                        # Wait for image container to be present - looking for the media slider images
                        WebDriverWait(driver, 10).until(
                            EC.presence_of_element_located((By.CSS_SELECTOR, ".phocus-feature-img"))
                        )
                        image_elements = driver.find_elements(By.CSS_SELECTOR, ".phocus-feature-img")
                        print(f"Found {len(image_elements)} potential images in the photo slider.")
                        
                        if image_elements:
                            # Get the starting image number for this kakao place
                            start_image_num = get_next_image_number(storage_bucket, kakao_place_id)
                            print(f"Starting image numbering from {start_image_num} for kakao place {kakao_place_id}")
                            
                            for i, img in enumerate(image_elements[:8]):  # Get up to 8 high-quality images
                                img_url = img.get_attribute('src')
                                if img_url and (img_url.startswith('http') or img_url.startswith('//')):
                                    # Ensure protocol is added
                                    if img_url.startswith("//"):
                                        img_url = "https:" + img_url
                                    
                                    # Calculate image number
                                    image_num = start_image_num + i
                                    img_filename = f'image_{image_num}.jpg'
                                    destination_blob_name = f'{kakao_place_id}/{img_filename}'
                                    
                                    print(f"  Uploading image {i+1}/{len(image_elements[:8])}: {img_url}")
                                    print(f"    → GCS path: {destination_blob_name}")
                                    
                                    # Upload image and get GCS URI
                                    gcs_uri = upload_image_to_storage(img_url, storage_bucket, destination_blob_name)
                                    if gcs_uri:
                                        image_gcs_uris.append(gcs_uri)
                                    else:
                                        print(f"    ❌ Failed to upload image {i+1}.")
                                else:
                                    print(f"  Skipping invalid image src {i+1}: {img_url}")
                        else:
                            print("No images found in photo slider.")
                            
                    except TimeoutException:
                        print(f"⚠️ Timeout waiting for images for {place_doc_id}. Proceeding without images.")
                    except Exception as e:
                        print(f"❌ Error processing images for {place_doc_id}: {str(e)}")
                    # --- End Image Processing ---
                    
                    # --- Update MongoDB Document ---
                    update_place_with_images_retrieved(db, place_id, place_details)
                    processed_count += 1
                    print(f"✅ Successfully processed place {place_doc_id} ({len(image_gcs_uris)} images uploaded).")
                    # --- End MongoDB Update ---
                    
                except Exception as e:
                    print(f"❌ Error processing {place_name_log} (ID: {place_doc_id}): {str(e)}")
                    error_count += 1
                    # If there's a driver error, try to recreate it
                    try:
                        driver.current_url
                    except Exception:
                        print("⚠️ Driver session lost. Will recreate on next place.")
                        try:
                            driver.quit()
                        except:
                            pass
                        driver = None
                
                # Add delay to avoid rate limiting
                time.sleep(3)
            
            print(f"\n✅ Batch finished. Processed: {processed_count}, Errors: {error_count}")
            
    except KeyboardInterrupt:
        print("\n\nGracefully shutting down...")
    finally:
        # Close the Chrome driver on exit
        if driver:
            try:
                print("🔒 Closing Chrome driver...")
                driver.quit()
                print("✅ Chrome driver closed.")
            except Exception as e:
                print(f"⚠️ Error closing Chrome driver: {e}")
        
        print("Kakao Image Retriever stopped.")
        print(f"Final stats - Processed: {processed_count}, Errors: {error_count}")

if __name__ == "__main__":
    main()
