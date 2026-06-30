import { Document } from 'mongoose'

export interface LocationInfo {
  location_type: string
  location: string
}

export interface LocationEnrichment {
  original: string
  geometry: {
    lat: number
    lng: number
  }
  place_id?: string
  source?: string
  confidence?: string
  verified?: boolean
  google_place_id?: string
  kakao_place_id?: string
  rating?: number
  user_ratings_total?: number
  price_level?: string
}

export interface PlaceDocument extends Document {
  _id: string
  source_video_id: string
  source_video_title?: string
  source_video_description?: string
  source_channel_title?: string
  analysis_timestamp: Date
  is_korea: boolean
  is_relevant: boolean
  is_liked: boolean
  category: string
  food_type?: string
  main_subject: string
  detailed_description: string
  actions: string[]
  setting?: string
  key_objects: string[]
  mood?: string
  group_size?: number
  location_type?: string
  location?: string
  transcript?: string
  transcript_en?: string
  ocr_text?: string
  relevant_caption: boolean
  estimated_cost?: string
  recommended_time?: string
  accessibility?: string
  local_insights?: string
  grounded_knowledge?: string
  google_maps_link?: string
  website?: string
  location_enrichment?: LocationEnrichment
  rank_score?: number
  created_at: Date
  updated_at: Date
}

export interface VideoAnalysisDocument extends Document {
  _id: string
  video_id: string
  video_title: string
  video_description?: string
  channel_title?: string
  analysis_timestamp: Date
  success: boolean
  places_count: number
  error_message?: string
  duration?: number
  view_count?: number
  like_count?: number
  comment_count?: number
  gcs_path?: string
  url?: string
  published_at?: Date
  source: string
  processed_at: Date
  created_at: Date
  updated_at: Date
}

export interface UserDocument extends Document {
  _id: string
  username: string
  email: string
  display_name?: string
  preferred_categories?: string[]
  preferred_locations?: string[]
  is_active: boolean
  is_verified: boolean
  created_at: Date
  updated_at: Date
  last_login?: Date
}

export interface BookmarkDocument extends Document {
  _id: string
  user_id: string
  place_id: string
  notes?: string
  tags?: string[]
  priority: number
  is_visited: boolean
  visited_at?: Date
  created_at: Date
  updated_at: Date
}

// Legacy interface for backward compatibility
export interface Location {
  location_type: string
  location: string
}

// Minimal recommendation for initial load (only essential data)
export interface MinimalRecommendation {
  _id: string
  category: string
  coordinates: [number, number]
  location: Location
  source_video_id: string
  // Carried so the client can build image URLs for prefetching without a full-record fetch.
  google_place_id?: string
  kakao_place_id?: string
}

// One physical place, after collapsing per-video duplicates on the client.
// videoDocIds carries every underlying minimal doc _id so the Inspire flow
// can expand back to per-video records.
export interface DedupedRecommendation extends MinimalRecommendation {
  videoCount: number
  videoDocIds: string[]
}

export interface Recommendation {
  _id?: string
  source_video_id: string
  is_korea: boolean
  is_relevant: boolean
  category: string
  main_subject: string
  food_type: string
  detailed_description: string
  actions: string[]
  setting: string
  key_objects: string[]
  mood: string
  group_size: number
  location: Location
  transcript: string
  transcript_en: string
  ocr_text: string
  relevant_caption: boolean
  estimated_cost: string
  recommended_time: string
  accessibility: string
  local_insights: string
  grounded_knowledge: string
  google_maps_link: string
  website: string
  coordinates?: [number, number]
  location_enrichment?: LocationEnrichment
}
