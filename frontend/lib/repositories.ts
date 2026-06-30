import { Place, VideoAnalysis, User, Bookmark } from './models'
import { PlaceDocument, VideoAnalysisDocument, UserDocument, BookmarkDocument } from './types'

export class PlaceRepository {
  async create(placeData: Partial<PlaceDocument>): Promise<PlaceDocument> {
    const place = new Place(placeData)
    return await place.save()
  }

  async createMany(placesData: Partial<PlaceDocument>[]): Promise<PlaceDocument[]> {
    return await Place.insertMany(placesData)
  }

  async findById(id: string): Promise<PlaceDocument | null> {
    return await Place.findById(id)
  }

  async findByVideoId(videoId: string): Promise<PlaceDocument[]> {
    return await Place.find({ source_video_id: videoId })
  }

  async findByCategory(category: string): Promise<PlaceDocument[]> {
    return await Place.find({ category })
  }

  async findRelevantKoreanPlaces(): Promise<PlaceDocument[]> {
    return await Place.find({
      is_korea: true,
      is_relevant: true
    })
  }

  async findAll(): Promise<PlaceDocument[]> {
    return await Place.find({})
  }

  async search(query: string): Promise<PlaceDocument[]> {
    const regex = new RegExp(query, 'i')
    return await Place.find({
      $or: [
        { main_subject: regex },
        { category: regex },
        { location: regex },
        { detailed_description: regex },
        { food_type: regex },
        { actions: { $in: [regex] } },
        { mood: regex }
      ]
    })
  }

  async updateLikeStatus(id: string, isLiked: boolean): Promise<PlaceDocument | null> {
    return await Place.findByIdAndUpdate(id, { is_liked: isLiked }, { new: true })
  }

  async deleteByVideoId(videoId: string): Promise<number> {
    const result = await Place.deleteMany({ source_video_id: videoId })
    return result.deletedCount || 0
  }

  async deleteById(id: string): Promise<boolean> {
    const result = await Place.findByIdAndDelete(id)
    return !!result
  }
}

export class VideoAnalysisRepository {
  async create(analysisData: Partial<VideoAnalysisDocument>): Promise<VideoAnalysisDocument> {
    const analysis = new VideoAnalysis(analysisData)
    return await analysis.save()
  }

  async findById(id: string): Promise<VideoAnalysisDocument | null> {
    return await VideoAnalysis.findById(id)
  }

  async findByVideoId(videoId: string): Promise<VideoAnalysisDocument | null> {
    return await VideoAnalysis.findOne({ video_id: videoId })
  }

  async findSuccessfulAnalyses(): Promise<VideoAnalysisDocument[]> {
    return await VideoAnalysis.find({ success: true })
  }

  async findAll(): Promise<VideoAnalysisDocument[]> {
    return await VideoAnalysis.find({})
  }

  async updateAnalysis(videoId: string, updateData: Partial<VideoAnalysisDocument>): Promise<VideoAnalysisDocument | null> {
    return await VideoAnalysis.findOneAndUpdate(
      { video_id: videoId },
      updateData,
      { new: true }
    )
  }

  async deleteByVideoId(videoId: string): Promise<boolean> {
    const result = await VideoAnalysis.findOneAndDelete({ video_id: videoId })
    return !!result
  }

  async deleteById(id: string): Promise<boolean> {
    const result = await VideoAnalysis.findByIdAndDelete(id)
    return !!result
  }
}

export class UserRepository {
  async create(userData: Partial<UserDocument>): Promise<UserDocument> {
    const user = new User(userData)
    return await user.save()
  }

  async findById(id: string): Promise<UserDocument | null> {
    return await User.findById(id)
  }

  async findByUsername(username: string): Promise<UserDocument | null> {
    return await User.findOne({ username })
  }

  async findByEmail(email: string): Promise<UserDocument | null> {
    return await User.findOne({ email })
  }

  async findAll(): Promise<UserDocument[]> {
    return await User.find({})
  }

  async findActiveUsers(): Promise<UserDocument[]> {
    return await User.find({ is_active: true })
  }

  async updateUser(id: string, updateData: Partial<UserDocument>): Promise<UserDocument | null> {
    return await User.findByIdAndUpdate(id, updateData, { new: true })
  }

  async updateLastLogin(id: string): Promise<UserDocument | null> {
    return await User.findByIdAndUpdate(id, { last_login: new Date() }, { new: true })
  }

  async deleteUser(id: string): Promise<boolean> {
    const result = await User.findByIdAndDelete(id)
    return !!result
  }
}

export class BookmarkRepository {
  async create(bookmarkData: Partial<BookmarkDocument>): Promise<BookmarkDocument> {
    const bookmark = new Bookmark(bookmarkData)
    return await bookmark.save()
  }

  async findById(id: string): Promise<BookmarkDocument | null> {
    return await Bookmark.findById(id)
  }

  async findByUserId(userId: string): Promise<BookmarkDocument[]> {
    return await Bookmark.find({ user_id: userId })
  }

  async findByPlaceId(placeId: string): Promise<BookmarkDocument[]> {
    return await Bookmark.find({ place_id: placeId })
  }

  async findByUserAndPlace(userId: string, placeId: string): Promise<BookmarkDocument | null> {
    return await Bookmark.findOne({ user_id: userId, place_id: placeId })
  }

  async findVisitedByUserId(userId: string): Promise<BookmarkDocument[]> {
    return await Bookmark.find({ user_id: userId, is_visited: true })
  }

  async findAll(): Promise<BookmarkDocument[]> {
    return await Bookmark.find({})
  }

  async updateBookmark(id: string, updateData: Partial<BookmarkDocument>): Promise<BookmarkDocument | null> {
    return await Bookmark.findByIdAndUpdate(id, updateData, { new: true })
  }

  async markAsVisited(id: string): Promise<BookmarkDocument | null> {
    return await Bookmark.findByIdAndUpdate(
      id,
      { is_visited: true, visited_at: new Date() },
      { new: true }
    )
  }

  async deleteBookmark(id: string): Promise<boolean> {
    const result = await Bookmark.findByIdAndDelete(id)
    return !!result
  }

  async deleteByUserAndPlace(userId: string, placeId: string): Promise<boolean> {
    const result = await Bookmark.findOneAndDelete({ user_id: userId, place_id: placeId })
    return !!result
  }
}

// Export repository instances
export const placeRepository = new PlaceRepository()
export const videoAnalysisRepository = new VideoAnalysisRepository()
export const userRepository = new UserRepository()
export const bookmarkRepository = new BookmarkRepository()


