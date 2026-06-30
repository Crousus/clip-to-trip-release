/**
 * Country configuration utilities
 * Parses environment variables and provides country-related helpers
 */

// Client-side country configuration
export interface CountryConfig {
  code: string
  collection: string
  pineconeNamespace: string
}

let cachedConfig: CountryConfig[] | null = null

/**
 * Parse countries from environment variables (client-side)
 * Note: This only works in browser context where env vars are exposed via Next.js public env vars
 * For server-side, use server-country.ts
 */
export function getCountriesConfig(): CountryConfig[] {
  if (typeof window === 'undefined') {
    // Server-side: return empty array, use server-country.ts instead
    return []
  }

  if (cachedConfig) {
    return cachedConfig
  }

  // In Next.js, we need to expose these via NEXT_PUBLIC_ prefix or use API route
  // For now, we'll get them from an API endpoint
  cachedConfig = []
  return cachedConfig
}

/**
 * Get current country from URL or localStorage
 * Fallback chain: URL param → localStorage → default → first country
 */
export function getCurrentCountry(): string {
  if (typeof window === 'undefined') {
    return 'korea' // Default for SSR
  }

  // Try URL parameter first
  const urlParams = new URLSearchParams(window.location.search)
  const countryFromUrl = urlParams.get('country')
  if (countryFromUrl) {
    return countryFromUrl.toLowerCase()
  }

  // Try localStorage
  const countryFromStorage = localStorage.getItem('selected_country')
  if (countryFromStorage) {
    return countryFromStorage.toLowerCase()
  }

  // Fallback to default
  return 'korea'
}

/**
 * Set current country in localStorage and URL
 */
export function setCurrentCountry(country: string): void {
  if (typeof window === 'undefined') {
    return
  }

  const normalizedCountry = country.toLowerCase()
  localStorage.setItem('selected_country', normalizedCountry)
  
  // Update URL without reload
  const url = new URL(window.location.href)
  url.searchParams.set('country', normalizedCountry)
  window.history.pushState({}, '', url.toString())
}

/**
 * Check if the current country is Korea (for Kakao Maps visibility)
 */
export function isKoreaCountry(country?: string): boolean {
  const currentCountry = country || getCurrentCountry()
  // Both 'korea' and 'seoul' use Kakao place IDs and the flat images/{kakao_id}/ GCS path
  const c = currentCountry.toLowerCase()
  return c === 'korea' || c === 'seoul'
}

/**
 * Returns the GCS key used to look up images: the "{prefix}{id}" segment after "images/".
 *
 * Kakao-scraped places (kakao_place_id present) are stored flat:
 *   images/{kakao_place_id}/image_N.jpg  (no country folder)
 * Google Stage-4 places are stored with a country folder:
 *   images/{country}/{google_place_id}/image_N.jpg
 *
 * This means a Seoul place may use either path depending on which scraper ran.
 */
export function getImageGCSKey(
  item: { location_enrichment?: { kakao_place_id?: string; google_place_id?: string } },
  country?: string
): string | undefined {
  const resolvedCountry = (country || getCurrentCountry()).toLowerCase()
  const kakaoId = item.location_enrichment?.kakao_place_id
  const googleId = item.location_enrichment?.google_place_id

  if (kakaoId) {
    return kakaoId  // flat path, no country prefix
  }
  if (googleId) {
    return `${resolvedCountry}/${googleId}`
  }
  return undefined
}

/** @deprecated Use getImageGCSKey instead */
export function getImagePlaceId(
  item: { location_enrichment?: { kakao_place_id?: string; google_place_id?: string } },
  country?: string
): string | undefined {
  return getImageGCSKey(item, country)
}

/** @deprecated Use getImageGCSKey instead */
export function getImagePathPrefix(_country?: string): string {
  return ''
}

/**
 * Build the API URL for serving videos stored under video_original/{country}/{video_id}.mp4
 */
export function buildVideoApiUrl(videoId: string, country?: string): string {
  if (!videoId) return ''
  const normalizedCountry = (country || getCurrentCountry()).toLowerCase()
  const normalizedId = videoId.endsWith(".mp4") ? videoId : `${videoId}.mp4`
  return `/api/videos/show/${normalizedCountry}/${normalizedId}`
}

export interface CountryOption {
  code: string
  displayName: string
  mapCenter?: { lat: number; lng: number; zoom: number }
}

/**
 * Get available countries list (for client-side display)
 * Fetches from API endpoint which auto-detects from MongoDB datasets collection
 */
export async function getAvailableCountries(): Promise<CountryOption[]> {
  try {
    const response = await fetch('/api/countries')
    if (response.ok) {
      return await response.json()
    }
  } catch (error) {
    console.error('Error fetching available countries:', error)
  }
  return [{ code: 'korea', displayName: 'South Korea' }]
}

