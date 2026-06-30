import { NextRequest, NextResponse } from 'next/server'
import { connectToDatabase, PlaceRepository } from '@/lib/server-database'
import { getCountryFromRequest, getCollectionForCountry } from '@/lib/server-country'

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ id: string }> }
) {
  try {
    await connectToDatabase()
    const { id } = await context.params
    const country = getCountryFromRequest(request)
    const collectionName = await getCollectionForCountry(country)
    const repository = new PlaceRepository(collectionName)
    
    const place = await repository.findById(id)
    
    if (!place) {
      return NextResponse.json({ error: 'Place not found' }, { status: 404 })
    }
    
    return NextResponse.json(place)
  } catch (error) {
    console.error('Error loading recommendation:', error)
    return NextResponse.json({ error: 'Failed to load recommendation' }, { status: 500 })
  }
}


