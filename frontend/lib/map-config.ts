/**
 * Frontend map configuration
 * Map centers for each country
 */

export interface MapCenter {
  lat: number
  lng: number
  zoom: number
}

export const MAP_CENTERS: Record<string, MapCenter> = {
  // Country-scope views
  korea: {
    lat: 36.0,
    lng: 128.0,
    zoom: 7
  },
  switzerland: {
    lat: 46.8,
    lng: 8.2,
    zoom: 8
  },
  italy: {
    lat: 42.7,
    lng: 12.5,
    zoom: 6
  },
  // City-scope views
  seoul: {
    lat: 37.5665,
    lng: 126.978,
    zoom: 12
  },
  rome: {
    lat: 41.9,
    lng: 12.5,
    zoom: 12
  },
  zurich: {
    lat: 47.38,
    lng: 8.54,
    zoom: 13
  }
}

/**
 * Get map center for a country
 * Returns default Korea center if country not found
 */
export function getMapCenterForCountry(country: string): MapCenter {
  const normalizedCountry = country.toLowerCase()
  return MAP_CENTERS[normalizedCountry] || MAP_CENTERS.korea
}


