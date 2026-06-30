/**
 * Server-side country configuration utilities
 * Parses environment variables and provides country-related helpers for API routes.
 * Auto-detects available datasets from the MongoDB `datasets` collection.
 */

import mongoose from 'mongoose'

export interface MapCenter {
  lat: number
  lng: number
  zoom: number
}

export interface CountryConfig {
  code: string
  collection: string
  pineconeNamespace: string
  displayName?: string
  mapCenter?: MapCenter
  videoStoragePrefix: string
}

// Dataset document shape from MongoDB `datasets` collection
interface DatasetDoc {
  _id: string
  display_name?: string
  mongodb_collection_places: string
  pinecone_namespace: string
  video_storage_prefix?: string
  status?: string
}

let cachedEnvConfig: CountryConfig[] | null = null
let cachedDbDatasets: CountryConfig[] | null = null

/**
 * Parse countries from environment variables (sync fallback)
 */
export function getCountriesConfig(): CountryConfig[] {
  if (cachedEnvConfig) {
    return cachedEnvConfig
  }

  const countriesStr = process.env.COUNTRIES || 'korea'
  const collectionsStr = process.env.COLLECTIONS || 'places_korea'
  const namespacesStr = process.env.PINECONE_NAMESPACES || 'korea'

  const countries = countriesStr.split(',').map(c => c.trim())
  const collections = collectionsStr.split(',').map(c => c.trim())
  const namespaces = namespacesStr.split(',').map(c => c.trim())

  const maxLength = Math.max(countries.length, collections.length, namespaces.length)

  cachedEnvConfig = countries.slice(0, maxLength).map((code, index) => ({
    code: code.toLowerCase(),
    collection: collections[index] || `places_${code.toLowerCase()}`,
    pineconeNamespace: namespaces[index] || code.toLowerCase(),
    videoStoragePrefix: code.toLowerCase(),
  }))

  return cachedEnvConfig
}

/**
 * Load all active datasets from MongoDB `datasets` collection.
 * Only returns datasets whose places collection is non-empty.
 */
async function loadDatasetsFromDB(): Promise<CountryConfig[]> {
  if (cachedDbDatasets) {
    return cachedDbDatasets
  }

  try {
    const db = mongoose.connection.db
    if (!db) return []

    const docs: DatasetDoc[] = await db
      .collection('datasets')
      .find({ status: 'active' })
      .project({ _id: 1, display_name: 1, mongodb_collection_places: 1, pinecone_namespace: 1, video_storage_prefix: 1 })
      .toArray() as DatasetDoc[]

    // Filter to only datasets whose collection actually has documents
    const results: CountryConfig[] = []
    for (const doc of docs) {
      const count = await db.collection(doc.mongodb_collection_places).countDocuments({}, { limit: 1 })
      if (count > 0) {
        const sample = await db
          .collection(doc.mongodb_collection_places)
          .find({ 'location_enrichment.geometry.lat': { $exists: true } })
          .project({ 'location_enrichment.geometry': 1 })
          .limit(100)
          .toArray()

        const coords = sample
          .map((p: any) => p.location_enrichment?.geometry)
          .filter((g: any): g is { lat: number; lng: number } =>
            typeof g?.lat === 'number' && typeof g?.lng === 'number'
          )

        let mapCenter: MapCenter | undefined
        if (coords.length > 0) {
          const avgLat = coords.reduce((s, c) => s + c.lat, 0) / coords.length
          const avgLng = coords.reduce((s, c) => s + c.lng, 0) / coords.length
          const latSpan = Math.max(...coords.map(c => c.lat)) - Math.min(...coords.map(c => c.lat))
          const lngSpan = Math.max(...coords.map(c => c.lng)) - Math.min(...coords.map(c => c.lng))
          const span = Math.max(latSpan, lngSpan)
          const zoom = span < 1 ? 11 : span < 2 ? 10 : span < 5 ? 9 : span < 10 ? 8 : span < 20 ? 7 : 6
          mapCenter = { lat: avgLat, lng: avgLng, zoom }
        }

        results.push({
          code: doc._id.toLowerCase(),
          collection: doc.mongodb_collection_places,
          pineconeNamespace: doc.pinecone_namespace,
          displayName: doc.display_name,
          mapCenter,
          videoStoragePrefix:
            doc.video_storage_prefix ?? doc.display_name?.toLowerCase() ?? doc._id.toLowerCase(),
        })
      }
    }

    cachedDbDatasets = results
    return results
  } catch {
    return []
  }
}

/**
 * Get dataset config for a specific country, checking DB first then env vars.
 */
async function getDatasetConfig(countryCode: string): Promise<CountryConfig | null> {
  const normalized = countryCode.toLowerCase()

  const dbDatasets = await loadDatasetsFromDB()
  const fromDB = dbDatasets.find(d => d.code === normalized)
  if (fromDB) return fromDB

  // Fall back to env var config
  return getCountriesConfig().find(c => c.code === normalized) || null
}

/**
 * Get default country from env or first country in list
 */
export function getDefaultCountry(): string {
  const defaultCountry = process.env.DEFAULT_COUNTRY
  if (defaultCountry) return defaultCountry.toLowerCase()
  const config = getCountriesConfig()
  return config.length > 0 ? config[0].code : 'korea'
}

/**
 * Get collection name for a country (checks DB first, falls back to env vars)
 */
export async function getCollectionForCountry(countryCode: string): Promise<string> {
  const config = await getDatasetConfig(countryCode)
  return config?.collection ?? `places_${countryCode.toLowerCase()}`
}

/**
 * Get Pinecone namespace for a country (checks DB first, falls back to env vars)
 */
export async function getPineconeNamespaceForCountry(countryCode: string): Promise<string> {
  const config = await getDatasetConfig(countryCode)
  return config?.pineconeNamespace ?? countryCode.toLowerCase()
}

/**
 * Resolve the S3 folder name where this country's videos live.
 * The data pipeline historically used the dataset's display name (lowercased) as the
 * folder, so we honor that mapping per dataset rather than assuming `_id` matches.
 */
export async function getVideoStoragePrefixForCountry(countryCode: string): Promise<string> {
  const config = await getDatasetConfig(countryCode)
  return config?.videoStoragePrefix ?? countryCode.toLowerCase()
}

/**
 * Get country from Next.js request (query params).
 * Accepts any well-formed country code — validation happens in the collection lookup.
 */
export function getCountryFromRequest(request: { url?: string }): string {
  if (!request.url) return getDefaultCountry()

  try {
    const url = new URL(request.url)
    const countryParam = url.searchParams.get('country')
    if (countryParam) return countryParam.toLowerCase()
  } catch {
    // ignore
  }

  return getDefaultCountry()
}

/**
 * Check if country is Korea (for Kakao Maps visibility)
 */
export function isKoreaCountry(countryCode: string): boolean {
  return countryCode.toLowerCase() === 'korea'
}

/**
 * Get available countries list — auto-detected from DB, with env vars as fallback
 */
export async function getAvailableCountries(): Promise<string[]> {
  const dbDatasets = await loadDatasetsFromDB()
  if (dbDatasets.length > 0) return dbDatasets.map(d => d.code)
  return getCountriesConfig().map(c => c.code)
}

/**
 * Get available countries with display names
 */
export async function getAvailableCountriesWithNames(): Promise<{ code: string; displayName: string; mapCenter?: MapCenter }[]> {
  const dbDatasets = await loadDatasetsFromDB()
  if (dbDatasets.length > 0) {
    return dbDatasets.map(d => ({
      code: d.code,
      displayName: d.displayName ?? (d.code.charAt(0).toUpperCase() + d.code.slice(1)),
      mapCenter: d.mapCenter,
    }))
  }
  return getCountriesConfig().map(c => ({
    code: c.code,
    displayName: c.code.charAt(0).toUpperCase() + c.code.slice(1)
  }))
}

