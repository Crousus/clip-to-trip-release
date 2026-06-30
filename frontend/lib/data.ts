import type { Recommendation, PlaceDocument, MinimalRecommendation } from "./types"
import { getCurrentCountry } from "./country-config"

// Helper function to convert PlaceDocument to Recommendation
export function placeToRecommendation(place: PlaceDocument): Recommendation {
  const coordinates: [number, number] | undefined = place.location_enrichment?.geometry
    ? [place.location_enrichment.geometry.lat, place.location_enrichment.geometry.lng]
    : undefined

  return {
    _id: place._id?.toString() || Math.random().toString(),
    source_video_id: place.source_video_id,
    is_korea: place.is_korea,
    is_relevant: place.is_relevant,
    category: place.category,
    main_subject: place.main_subject,
    food_type: place.food_type || "",
    detailed_description: place.detailed_description,
    actions: place.actions,
    setting: place.setting || "",
    key_objects: place.key_objects,
    mood: place.mood || "",
    group_size: place.group_size || -1,
      location: {
      location_type: place.location_type || "",
      location: place.location || ""
    },
    transcript: place.transcript || "",
    transcript_en: place.transcript_en || "",
    ocr_text: place.ocr_text || "",
    relevant_caption: place.relevant_caption,
    estimated_cost: place.estimated_cost || "",
    recommended_time: place.recommended_time || "",
    accessibility: place.accessibility || "",
    local_insights: place.local_insights || "",
    grounded_knowledge: place.grounded_knowledge || "",
    google_maps_link: place.google_maps_link || "",
    website: place.website || "",
    coordinates: coordinates,
    location_enrichment: place.location_enrichment
  }
}

// Remove the module declaration we don't need anymore

export async function loadMinimalRecommendations(): Promise<MinimalRecommendation[]> {
  try {
    const country = getCurrentCountry()
    const url = `/api/recommendations/minimal?country=${encodeURIComponent(country)}`
    const response = await fetch(url)
    if (!response.ok) {
      throw new Error('Failed to fetch minimal recommendations')
    }
    const minimalPlaces: MinimalRecommendation[] = await response.json()
    return minimalPlaces
  } catch (error) {
    console.error('Error loading minimal recommendations:', error)
    return []
  }
}

// Thrown when the detail endpoint returns 404 — usually means a pipeline swap
// renamed the underlying Mongo doc and the client is holding a stale _id.
export class StaleIdError extends Error {
  constructor(public id: string) {
    super(`Stale _id: ${id}`)
    this.name = 'StaleIdError'
  }
}

export async function loadFullRecommendation(id: string): Promise<Recommendation | null> {
  const country = getCurrentCountry()
  const url = `/api/recommendations/${id}?country=${encodeURIComponent(country)}`
  const response = await fetch(url)
  if (response.status === 404) {
    throw new StaleIdError(id)
  }
  if (!response.ok) {
    throw new Error('Failed to fetch recommendation')
  }
  const place: PlaceDocument = await response.json()
  return placeToRecommendation(place)
}

export async function loadRecommendations(): Promise<Recommendation[]> {
  try {
    const country = getCurrentCountry()
    const url = `/api/recommendations?country=${encodeURIComponent(country)}`
    const response = await fetch(url)
    if (!response.ok) {
      throw new Error('Failed to fetch recommendations')
    }
    const places: PlaceDocument[] = await response.json()
    return places.map(placeToRecommendation)
  } catch (error) {
    console.error('Error loading recommendations:', error)
    // Fallback to empty array if API is not available
    return []
  }
}

export async function searchRecommendations(query: string): Promise<Recommendation[]> {
  try {
    const country = getCurrentCountry()
    const url = `/api/search?q=${encodeURIComponent(query)}&country=${encodeURIComponent(country)}`
    const response = await fetch(url)
    if (!response.ok) {
      throw new Error('Failed to search recommendations')
    }
    const places: PlaceDocument[] = await response.json()
    return places.map(placeToRecommendation)
  } catch (error) {
    console.error('Error searching recommendations:', error)
    return []
  }
}