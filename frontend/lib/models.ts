import mongoose, { Schema } from 'mongoose'
import { PlaceDocument, VideoAnalysisDocument, UserDocument, BookmarkDocument } from './types'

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
  user_id: { type: String, required: true, index: true },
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


