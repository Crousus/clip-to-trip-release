import { NextRequest, NextResponse } from 'next/server'
import { connectToDatabase, Bookmark } from '@/lib/server-database'
import type { Recommendation } from '@/lib/types'

export async function GET(request: NextRequest) {
  try {
    await connectToDatabase()

    const { searchParams } = new URL(request.url)
    const placeId = searchParams.get('place_id')
    const userId = searchParams.get('user_id') || 'anonymous'

    if (!placeId) {
      return NextResponse.json(
        { error: 'place_id parameter is required' },
        { status: 400 }
      )
    }

    const bookmark = await Bookmark.findOne({
      user_id: userId,
      place_id: placeId
    })

    return NextResponse.json({
      isSaved: !!bookmark,
      bookmark: bookmark || null
    })
  } catch (error) {
    console.error('Error checking saved status:', error)
    return NextResponse.json(
      { error: 'Failed to check saved status' },
      { status: 500 }
    )
  }
}

export async function POST(request: NextRequest) {
  try {
    await connectToDatabase()

    const body = await request.json()
    const recommendation: Recommendation = body.recommendation
    const userId = body.user_id || 'anonymous'

    if (!recommendation) {
      return NextResponse.json(
        { error: 'Recommendation data is required' },
        { status: 400 }
      )
    }

    if (!recommendation._id) {
      return NextResponse.json(
        { error: 'Recommendation ID is required' },
        { status: 400 }
      )
    }

    // Check if bookmark already exists for this user and place
    const existing = await Bookmark.findOne({
      user_id: userId,
      place_id: recommendation._id
    })

    if (existing) {
      return NextResponse.json(
        { 
          message: 'Recommendation already saved',
          bookmark: existing
        },
        { status: 200 }
      )
    }

    // Create new bookmark
    const bookmark = new Bookmark({
      user_id: userId,
      place_id: recommendation._id,
      priority: 1,
      is_visited: false
    })

    await bookmark.save()

    return NextResponse.json(
      { 
        message: 'Recommendation saved successfully',
        bookmark
      },
      { status: 201 }
    )
  } catch (error) {
    console.error('Error saving recommendation:', error)
    return NextResponse.json(
      { error: 'Failed to save recommendation' },
      { status: 500 }
    )
  }
}

export async function DELETE(request: NextRequest) {
  try {
    await connectToDatabase()

    const { searchParams } = new URL(request.url)
    const placeId = searchParams.get('place_id')
    const userId = searchParams.get('user_id') || 'anonymous'

    if (!placeId) {
      return NextResponse.json(
        { error: 'place_id parameter is required' },
        { status: 400 }
      )
    }

    const result = await Bookmark.findOneAndDelete({
      user_id: userId,
      place_id: placeId
    })

    if (!result) {
      return NextResponse.json(
        { error: 'Bookmark not found' },
        { status: 404 }
      )
    }

    return NextResponse.json({
      message: 'Recommendation unsaved successfully',
      bookmark: result
    })
  } catch (error) {
    console.error('Error unsaving recommendation:', error)
    return NextResponse.json(
      { error: 'Failed to unsave recommendation' },
      { status: 500 }
    )
  }
}

