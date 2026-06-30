import { NextRequest, NextResponse } from 'next/server'
import { connectToDatabase, PlaceRepository } from '@/lib/server-database'
import { getCountryFromRequest, getCollectionForCountry } from '@/lib/server-country'

// Fallback sample data when MongoDB is not available
const fallbackData = [
  {
    _id: 'fallback_1',
    source_video_id: 'sample_video_1',
    source_video_title: 'Korea Travel Guide',
    source_video_description: 'Amazing places to visit in Korea',
    source_channel_title: 'Travel Korea',
    analysis_timestamp: new Date(),
    is_korea: true,
    is_relevant: true,
    is_liked: false,
    category: 'Cafe',
    food_type: 'Specialty pastries, desserts, and coffee',
    main_subject: 'Cafe hopping in Seoul\'s Ikseondong area',
    detailed_description: 'Explore the charming and trendy cafes of Seoul, especially in the Ikseondong area. You\'ll find a delightful mix of traditional and modern aesthetics, offering unique and visually stunning pastries, desserts, and drinks.',
    actions: ['eating', 'drinking coffee', 'exploring', 'taking photos'],
    setting: 'A mix of modern and traditional-style cafes, some with outdoor seating and unique decor, set within narrow alleyways.',
    key_objects: ['pastries', 'croissants', 'strawberry toast', 'iced coffee', 'traditional Korean architecture'],
    mood: 'Trendy',
    group_size: 2,
    location_type: 'Neighborhood',
    location: 'Seoul, Jongno-gu, Ikseon-dong',
    transcript: 'One, go cafe hopping, especially in the Ikseondong area. There are so many unique and aesthetic cafes all over Seoul, you\'ll be overwhelmed by choices.',
    transcript_en: 'One, go cafe hopping, especially in the Ikseondong area. There are so many unique and aesthetic cafes all over Seoul, you\'ll be overwhelmed by choices.',
    ocr_text: '1. Go cafe hopping\n1. CAFE HOPPING\nespecially in the\nIkseondong area\nthere are so\naesthetic cafes\nall over Seoul\nyou\'ll be overwhelmed\nby choices',
    relevant_caption: true,
    estimated_cost: '$$',
    recommended_time: 'Daytime',
    accessibility: 'The alleyways can be narrow and crowded, and many cafes are in renovated traditional houses which may have steps and not be fully accessible.',
    local_insights: 'The Ikseondong area is particularly recommended for its high concentration of unique and aesthetic cafes hidden in a maze of alleyways.',
    grounded_knowledge: 'Ikseon-dong is a neighborhood in Seoul known for its maze of narrow alleyways filled with renovated hanok (traditional Korean houses) that have been converted into cafes, restaurants, and shops.',
    google_maps_link: 'https://www.google.com/maps/place/Ikseon-dong,+Jongno-gu,+Seoul,+South+Korea/',
    website: 'N/A',
    created_at: new Date(),
    updated_at: new Date()
  }
]

export async function GET(request: NextRequest) {
  try {
    const { searchParams } = new URL(request.url)
    const query = searchParams.get('q')
    
    if (!query) {
      return NextResponse.json({ error: 'Query parameter is required' }, { status: 400 })
    }

    await connectToDatabase()
    const country = getCountryFromRequest(request)
    const collectionName = await getCollectionForCountry(country)
    const repository = new PlaceRepository(collectionName)
    const places = await repository.search(query)
    return NextResponse.json(places)
  } catch (error) {
    console.error('Error searching recommendations:', error)
    console.log('🔄 Falling back to sample data for search...')
    const { searchParams } = new URL(request.url)
    const query = searchParams.get('q') || ''
    // Return filtered fallback data based on query
    const filteredData = fallbackData.filter(place => 
      place.main_subject.toLowerCase().includes(query.toLowerCase()) ||
      place.category.toLowerCase().includes(query.toLowerCase()) ||
      place.location.toLowerCase().includes(query.toLowerCase())
    )
    return NextResponse.json(filteredData)
  }
}
