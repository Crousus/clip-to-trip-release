import { NextRequest, NextResponse } from 'next/server'
import { connectToDatabase, Place } from '@/lib/server-database'
import { pineconeIndex } from '@/lib/pinecone'
import { getCountryFromRequest, getCollectionForCountry, getPineconeNamespaceForCountry } from '@/lib/server-country'

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url)
    const query = searchParams.get('q')

    if (!query) {
      return NextResponse.json({ error: 'Query parameter is required' }, { status: 400 })
    }

    await connectToDatabase()
    const country = getCountryFromRequest(request)
    const [namespace, collectionName] = await Promise.all([
      getPineconeNamespaceForCountry(country),
      getCollectionForCountry(country),
    ])
    
    // Get the Place model for the country-specific collection
    const { getPlaceModelForCollection } = await import('@/lib/server-database')
    const PlaceModel = getPlaceModelForCollection(collectionName)
    
    const pineconeResponse = await pineconeIndex.namespace(namespace).searchRecords({
      query: {
        topK: 10,
        inputs: {
          text: query,
        },
      },
    })

    const internalIds: string[] = []
    if (pineconeResponse.result?.hits) {
      for (const hit of pineconeResponse.result.hits) {
        const placeIds = hit.fields?.place_ids as string | undefined
        if (placeIds) {
          try {
            const parsed = JSON.parse(placeIds)
            if (parsed.internal && Array.isArray(parsed.internal)) {
              internalIds.push(...parsed.internal)
            }
          } catch (e) {
            console.error('Failed to parse place_ids from Pinecone hit', e)
          }
        }
      }
    }

    if (internalIds.length === 0) {
      return NextResponse.json([])
    }

    const places = await PlaceModel.find({
      _id: { $in: internalIds },
    })

    return NextResponse.json(places)
  } catch (error) {
    console.error('Error in RAG search:', error)
    return NextResponse.json({ error: 'Failed to perform RAG search' }, { status: 500 })
  }
}
