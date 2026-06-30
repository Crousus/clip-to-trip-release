import { NextResponse } from 'next/server'
import { connectToDatabase } from '@/lib/server-database'
import { getAvailableCountriesWithNames } from '@/lib/server-country'

export async function GET() {
  try {
    await connectToDatabase()
    const countries = await getAvailableCountriesWithNames()
    return NextResponse.json(countries)
  } catch (error) {
    console.error('Error getting available countries:', error)
    return NextResponse.json([{ code: 'korea', displayName: 'South Korea' }], { status: 200 })
  }
}

