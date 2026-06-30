import mongoose, { Schema } from 'mongoose'
import { PlaceDocument, VideoAnalysisDocument, UserDocument, BookmarkDocument } from './types'

// Server-side database connection
let cachedConnection: typeof mongoose | null = null

export async function connectToDatabase() {
  if (cachedConnection) {
    return cachedConnection
  }

  try {
    const connectionString = process.env.MONGODB_URI || getConnectionString()
    console.log('🔗 Attempting to connect to MongoDB...')
    console.log('📍 Full connection string:', connectionString)
    
    const connection = await mongoose.connect(connectionString, {
      bufferCommands: false,
      serverSelectionTimeoutMS: 5000, // 5 second timeout
    })

    cachedConnection = connection
    console.log('✅ Connected to MongoDB successfully')
    return connection
  } catch (error) {
    console.error('❌ Error connecting to MongoDB:', error)
    console.error('💡 Make sure MongoDB is running and credentials are correct')
    console.error('💡 For local development, you can use: mongodb://localhost:27017/travel_buddy')
    throw error
  }
}

function getConnectionString(): string {
  const host = process.env.MONGO_HOST || 'localhost'
  const port = process.env.MONGO_PORT || '27017'
  const username = process.env.MONGO_USERNAME
  const password = process.env.MONGO_PASSWORD
  const database = process.env.MONGO_DATABASE || 'travel_buddy'
  
  if (username && password) {
    return `mongodb://${username}:${password}@${host}:${port}/${database}?authSource=admin`
  } else {
    return `mongodb://${host}:${port}/${database}`
  }
}

// Place Schema
const placeSchema = new Schema<PlaceDocument>({
  source_video_id: { type: String, required: true, index: true },
  source_video_title: { type: String },
  source_video_description: { type: String },
  source_channel_title: { type: String },
  analysis_timestamp: { type: Date, default: Date.now },
  is_korea: { type: Boolean, required: true, default: true },
  is_relevant: { type: Boolean, required: true, default: true },
  is_liked: { type: Boolean, default: false },
  category: { type: String, required: true, index: true },
  food_type: { type: String },
  main_subject: { type: String, required: true },
  detailed_description: { type: String, required: true },
  actions: [{ type: String }],
  setting: { type: String },
  key_objects: [{ type: String }],
  mood: { type: String },
  group_size: { type: Number },
  location_type: { type: String, index: true },
  location: { type: String },
  transcript: { type: String },
  transcript_en: { type: String },
  ocr_text: { type: String },
  relevant_caption: { type: Boolean, default: true },
  estimated_cost: { type: String },
  recommended_time: { type: String },
  accessibility: { type: String },
  local_insights: { type: String },
  grounded_knowledge: { type: String },
  google_maps_link: { type: String },
  website: { type: String },
  location_enrichment: {
    original: { type: String },
    geometry: {
      lat: { type: Number },
      lng: { type: Number }
    },
    place_id: { type: String },
    source: { type: String },
    confidence: { type: String },
    verified: { type: Boolean },
    google_place_id: { type: String },
    kakao_place_id: { type: String }
  },
  created_at: { type: Date, default: Date.now },
  updated_at: { type: Date, default: Date.now }
}, {
  timestamps: true
})

// Video Analysis Schema
const videoAnalysisSchema = new Schema<VideoAnalysisDocument>({
  video_id: { type: String, required: true, unique: true },
  video_title: { type: String, required: true },
  video_description: { type: String },
  channel_title: { type: String, index: true },
  analysis_timestamp: { type: Date, default: Date.now },
  success: { type: Boolean, required: true, default: false, index: true },
  places_count: { type: Number, default: 0 },
  error_message: { type: String },
  duration: { type: Number },
  view_count: { type: Number },
  like_count: { type: Number },
  comment_count: { type: Number },
  gcs_path: { type: String },
  url: { type: String },
  published_at: { type: Date },
  source: { type: String, default: 'youtube_manifest' },
  processed_at: { type: Date, default: Date.now },
  created_at: { type: Date, default: Date.now },
  updated_at: { type: Date, default: Date.now }
}, {
  timestamps: true
})

// User Schema
const userSchema = new Schema<UserDocument>({
  username: { type: String, required: true, unique: true, index: true },
  email: { type: String, required: true, unique: true, index: true },
  display_name: { type: String },
  preferred_categories: [{ type: String }],
  preferred_locations: [{ type: String }],
  is_active: { type: Boolean, default: true, index: true },
  is_verified: { type: Boolean, default: false },
  created_at: { type: Date, default: Date.now },
  updated_at: { type: Date, default: Date.now },
  last_login: { type: Date }
}, {
  timestamps: true
})

// Bookmark Schema
const bookmarkSchema = new Schema<BookmarkDocument>({
  user_id: { type: String, required: true, default: 'anonymous', index: true },
  place_id: { type: String, required: true, index: true },
  notes: { type: String },
  tags: [{ type: String }],
  priority: { type: Number, default: 1 },
  is_visited: { type: Boolean, default: false, index: true },
  visited_at: { type: Date },
  created_at: { type: Date, default: Date.now },
  updated_at: { type: Date, default: Date.now }
}, {
  timestamps: true
})

// Compound and additional indexes for better query performance
placeSchema.index({ is_korea: 1, is_relevant: 1 })
placeSchema.index({ created_at: 1 })
placeSchema.index({ analysis_timestamp: 1 })

videoAnalysisSchema.index({ analysis_timestamp: 1 })
videoAnalysisSchema.index({ processed_at: 1 })
videoAnalysisSchema.index({ source: 1 })

bookmarkSchema.index({ user_id: 1, place_id: 1 })
bookmarkSchema.index({ created_at: 1 })

// Create models
export const Place = mongoose.models.Place || mongoose.model<PlaceDocument>('Place', placeSchema)
export const VideoAnalysis = mongoose.models.VideoAnalysis || mongoose.model<VideoAnalysisDocument>('VideoAnalysis', videoAnalysisSchema)
export const User = mongoose.models.User || mongoose.model<UserDocument>('User', userSchema)
export const Bookmark = mongoose.models.Bookmark || mongoose.model<BookmarkDocument>('Bookmark', bookmarkSchema)

/**
 * Get a Place model for a specific collection name
 * This allows us to use different collections for different countries
 */
export function getPlaceModelForCollection(collectionName: string): mongoose.Model<PlaceDocument> {
  const modelName = `Place_${collectionName}`
  
  // Check if model already exists
  if (mongoose.models[modelName]) {
    return mongoose.models[modelName] as mongoose.Model<PlaceDocument>
  }
  
  // Create new model with custom collection name
  return mongoose.model<PlaceDocument>(modelName, placeSchema, collectionName)
}

// Repository classes for server-side use
export class PlaceRepository {
  private collectionName?: string
  private model?: mongoose.Model<PlaceDocument>

  constructor(collectionName?: string) {
    this.collectionName = collectionName
    if (collectionName) {
      this.model = getPlaceModelForCollection(collectionName)
    }
  }

  private getModel(): mongoose.Model<PlaceDocument> {
    return this.model || Place
  }

  async create(placeData: Partial<PlaceDocument>): Promise<PlaceDocument> {
    const Model = this.getModel()
    const place = new Model(placeData)
    return await place.save()
  }

  async createMany(placesData: Partial<PlaceDocument>[]): Promise<PlaceDocument[]> {
    const Model = this.getModel()
    return await Model.insertMany(placesData)
  }

  async findById(id: string): Promise<PlaceDocument | null> {
    const Model = this.getModel()
    return await Model.findById(id)
  }

  async findByVideoId(videoId: string): Promise<PlaceDocument[]> {
    const Model = this.getModel()
    return await Model.find({ source_video_id: videoId })
  }

  async findByCategory(category: string): Promise<PlaceDocument[]> {
    const Model = this.getModel()
    return await Model.find({ category })
  }

  async findRelevantKoreanPlaces(): Promise<PlaceDocument[]> {
    const Model = this.getModel()
    return await Model.find({
      is_korea: true,
      is_relevant: true
    })
  }

  async findRelevantPlaces(): Promise<PlaceDocument[]> {
    const Model = this.getModel()
    // Order by the frozen per-city video rank_score (denormalised onto each
    // place by compute_video_rank.py). Descending puts the better videos
    // first; Mongo sorts missing/null rank_score last, so unscored datasets
    // fall back to natural order. See docs/video-ranking-spec.md.
    return await Model.find({
      is_relevant: true
    }).sort({ rank_score: -1 })
  }

  async findAll(): Promise<PlaceDocument[]> {
    const Model = this.getModel()
    return await Model.find({})
  }

  async search(query: string): Promise<PlaceDocument[]> {
    const Model = this.getModel()
    const regex = new RegExp(query, 'i')
    return await Model.find({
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
    const Model = this.getModel()
    return await Model.findByIdAndUpdate(id, { is_liked: isLiked }, { new: true })
  }

  async deleteByVideoId(videoId: string): Promise<number> {
    const Model = this.getModel()
    const result = await Model.deleteMany({ source_video_id: videoId })
    return result.deletedCount || 0
  }

  async deleteById(id: string): Promise<boolean> {
    const Model = this.getModel()
    const result = await Model.findByIdAndDelete(id)
    return !!result
  }
}

// Default repository (backward compatibility)
export const placeRepository = new PlaceRepository()
