import { NextRequest, NextResponse } from 'next/server'
import { unstable_cache } from 'next/cache'
import { connectToDatabase, PlaceRepository } from '@/lib/server-database'
import { getCountryFromRequest, getCollectionForCountry } from '@/lib/server-country'

// Short cache TTL in dev so pipeline reruns surface within seconds; longer
// in prod where freshness matters less and Mongo round-trips do.
const REVALIDATE_SECONDS = process.env.NODE_ENV === 'development' ? 5 : 300

const getMinimalPlaces = unstable_cache(
  async (collectionName: string) => {
    const repository = new PlaceRepository(collectionName)
    const places = await repository.findRelevantPlaces()
    return places.map(place => ({
      _id: place._id.toString(),
      category: place.category,
      coordinates: place.location_enrichment?.geometry
        ? [place.location_enrichment.geometry.lat, place.location_enrichment.geometry.lng] as [number, number]
        : undefined,
      location: {
        location_type: place.location_type || '',
        location: place.location || ''
      },
      source_video_id: place.source_video_id,
      google_place_id: place.location_enrichment?.google_place_id,
      kakao_place_id: place.location_enrichment?.kakao_place_id
    })).filter(place => place.coordinates !== undefined)
  },
  ['minimal-recommendations'],
  { revalidate: REVALIDATE_SECONDS }
)

export async function GET(request: NextRequest) {
  try {
    await connectToDatabase()
    const country = getCountryFromRequest(request)
    const collectionName = await getCollectionForCountry(country)
    const minimalPlaces = await getMinimalPlaces(collectionName)
    return NextResponse.json(minimalPlaces)
  } catch (error) {
    console.error('Error loading minimal recommendations:', error)
    return NextResponse.json([], { status: 500 })
  }
}


