import { NextRequest, NextResponse } from 'next/server'
import { connectToDatabase, Bookmark } from '@/lib/server-database'

export async function GET(request: NextRequest) {
    try {
        await connectToDatabase()

        const { searchParams } = new URL(request.url)
        const userId = searchParams.get('user_id') || 'anonymous'

        const bookmarks = await Bookmark.find({ user_id: userId }).lean()

        const savedPlaces = bookmarks.map(b => ({
            place_id: b.place_id,
            saved_at: b.createdAt || b.created_at
        }))

        return NextResponse.json({ savedPlaces }, { status: 200 })
    } catch (error) {
        console.error('Error fetching saved places:', error)
        return NextResponse.json(
            { error: 'Failed to fetch saved places' },
            { status: 500 }
        )
    }
}
