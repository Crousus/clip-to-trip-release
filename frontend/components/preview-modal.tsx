"use client"

import {
  X,
  MapPin,
  Clock,
  DollarSign,
  Users,
  ExternalLink,
  Share2,
  Heart,
  ChevronLeft,
  ChevronRight,
  Star,
} from "lucide-react"
import { useState, useEffect } from "react"
import type { Recommendation } from "@/lib/types"
import MiniMap from "./mini-map"
import LazyImage, { ShimmerPlaceholder } from "./lazy-image"
import { isKoreaCountry, getImageGCSKey } from "@/lib/country-config"

interface PreviewModalProps {
  item: Recommendation
  onClose: () => void
}

export default function PreviewModal({ item, onClose }: PreviewModalProps) {
  const [isFavorite, setIsFavorite] = useState(false)
  const [images, setImages] = useState<string[]>([])
  const [isLoading, setIsLoading] = useState(true)
  const [zoomedImageIndex, setZoomedImageIndex] = useState<number | null>(null)

  useEffect(() => {
    const fetchImages = async () => {
      try {
        setIsLoading(true)
        const imageKey = getImageGCSKey(item)
        if (!imageKey) {
          setImages([])
          setIsLoading(false)
          return
        }

        const response = await fetch(`/api/images/${imageKey}`)
        if (response.ok) {
          const imageNames = await response.json()
          if (imageNames.length > 0) {
            setImages(imageNames.map((name: string) => `/api/images/show/${imageKey}/${name}`))
          } else {
            setImages([]) // No images found
          }
        } else {
          setImages([]) // API error
        }
      } catch (error) {
        console.error("Failed to fetch images:", error)
        setImages([]) // Fallback on error
      } finally {
        setIsLoading(false)
      }
    }

    fetchImages()
  }, [item])

  const [selectedImage, setSelectedImage] = useState("")

  useEffect(() => {
    if (images.length > 0) {
      setSelectedImage(images[0])
    } else {
      setSelectedImage("https://picsum.photos/800/600") // Default placeholder if no images
    }
  }, [images])

  const [thumbnailPage, setThumbnailPage] = useState(0)
  const thumbnailsPerPage = 4

  const handleNextThumbnails = () => {
    setThumbnailPage((prev) => (prev + 1) * thumbnailsPerPage < images.length ? prev + 1 : prev)
  }

  const handlePrevThumbnails = () => {
    setThumbnailPage((prev) => (prev > 0 ? prev - 1 : 0))
  }

  const paginatedThumbnails = images.slice(
    thumbnailPage * thumbnailsPerPage,
    (thumbnailPage + 1) * thumbnailsPerPage
  )

  const handleShare = async () => {
    if (navigator.share) {
      try {
        await navigator.share({
          title: item.main_subject,
          text: item.detailed_description,
          url: window.location.href,
        })
      } catch (err) {
        console.log("Share cancelled")
      }
    }
  }

  // Keyboard navigation for zoomed images
  useEffect(() => {
    if (zoomedImageIndex === null) return

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setZoomedImageIndex(null)
      } else if (e.key === 'ArrowLeft') {
        setZoomedImageIndex(prev => prev === null ? null : Math.max(0, prev - 1))
      } else if (e.key === 'ArrowRight') {
        setZoomedImageIndex(prev => prev === null ? null : Math.min(images.length - 1, prev + 1))
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [zoomedImageIndex, images.length])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/50 backdrop-blur-sm">
      <div className="flex items-start gap-6 max-w-7xl w-full mx-auto">
        {/* Left: Map */}
        {item.coordinates && (
          <div className="flex-1 h-[90vh] rounded-xl overflow-hidden shadow-2xl">
            <MiniMap center={item.coordinates as [number, number]} />
          </div>
        )}

        {/* Right: Details Panel */}
        <div className="bg-white dark:bg-slate-900 rounded-xl shadow-2xl w-full max-w-2xl h-[90vh] flex flex-col border border-slate-200 dark:border-slate-800 overflow-hidden">
          {/* Header */}
          <div className="sticky top-0 flex items-center justify-between p-6 border-b border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 flex-shrink-0">
            <div className="flex-1">
              <h2 className="text-2xl font-bold text-slate-900 dark:text-white">{item.main_subject}</h2>
              <p className="text-sm text-slate-600 dark:text-slate-400 mt-1 flex items-center gap-1">
                <MapPin className="w-4 h-4" />
                {item.location.location}
              </p>
            </div>
            <div className="flex items-center gap-2 flex-shrink-0">
              <button
                onClick={() => setIsFavorite(!isFavorite)}
                className="p-2 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors"
              >
                <Heart
                  className={`w-6 h-6 ${isFavorite ? "fill-red-500 text-red-500" : "text-slate-600 dark:text-slate-400"}`}
                />
              </button>
              {navigator.share && (
                <button
                  onClick={handleShare}
                  className="p-2 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors"
                >
                  <Share2 className="w-6 h-6 text-slate-600 dark:text-slate-400" />
                </button>
              )}
              <button
                onClick={onClose}
                className="p-2 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-lg transition-colors"
              >
                <X className="w-6 h-6 text-slate-600 dark:text-slate-400" />
              </button>
            </div>
          </div>

          {/* Content */}
          <div className="flex-1 overflow-y-auto">
            <div className="p-6 space-y-6">
              {/* Image Gallery */}
              <div className="flex gap-3 h-48">
                {/* Main Image */}
                <div className="w-1/2 h-full">
                  {isLoading ? (
                    <ShimmerPlaceholder className="rounded-lg" />
                  ) : (
                    <div
                      onClick={() => {
                        const currentIndex = images.indexOf(selectedImage)
                        if (currentIndex !== -1) {
                          setZoomedImageIndex(currentIndex)
                        }
                      }}
                      className="cursor-zoom-in w-full h-full"
                    >
                      <LazyImage
                        src={selectedImage}
                        alt="Selected"
                        className="w-full h-full object-cover rounded-lg"
                        placeholder={<ShimmerPlaceholder className="rounded-lg" />}
                      />
                    </div>
                  )}
                </div>
                {/* Thumbnails */}
                <div className="w-1/2 h-full relative">
                  <div className="grid grid-cols-2 grid-rows-2 gap-2 h-full">
                    {isLoading
                      ? Array.from({ length: 4 }).map((_, idx) => (
                        <ShimmerPlaceholder key={idx} className="rounded-md" />
                      ))
                      : paginatedThumbnails.map((img, idx) => {
                        const globalIdx = thumbnailPage * thumbnailsPerPage + idx
                        return (
                          <button
                            key={idx}
                            onClick={() => setSelectedImage(img)}
                            onDoubleClick={() => setZoomedImageIndex(globalIdx)}
                            className="h-full"
                          >
                            <LazyImage
                              src={img}
                              alt={`Thumbnail ${idx + 1}`}
                              className={`w-full h-full object-cover rounded-md border-2 ${selectedImage === img
                                  ? "border-emerald-500"
                                  : "border-transparent hover:border-emerald-400"
                                }`}
                              placeholder={<ShimmerPlaceholder className="rounded-md" />}
                            />
                          </button>
                        )
                      })}
                  </div>
                  {images.length > thumbnailsPerPage && (
                    <>
                      {thumbnailPage > 0 && (
                        <button
                          onClick={handlePrevThumbnails}
                          className="absolute -left-4 top-1/2 -translate-y-1/2 bg-white/80 dark:bg-slate-900/80 rounded-full p-1 shadow-md hover:bg-white dark:hover:bg-slate-900"
                        >
                          <ChevronLeft className="w-5 h-5" />
                        </button>
                      )}
                      {(thumbnailPage + 1) * thumbnailsPerPage < images.length && (
                        <button
                          onClick={handleNextThumbnails}
                          className="absolute -right-4 top-1/2 -translate-y-1/2 bg-white/80 dark:bg-slate-900/80 rounded-full p-1 shadow-md hover:bg-white dark:hover:bg-slate-900"
                        >
                          <ChevronRight className="w-5 h-5" />
                        </button>
                      )}
                    </>
                  )}
                </div>
              </div>

              {/* Category & Details */}
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-4 py-4 border-y border-slate-200 dark:border-slate-800">
                {item.category && (
                  <div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mb-1">Category</p>
                    <p className="font-semibold text-slate-900 dark:text-white text-sm">{item.category}</p>
                  </div>
                )}
                {item.estimated_cost && (
                  <div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1">
                      <DollarSign className="w-3 h-3" /> Cost
                    </p>
                    <p className="font-semibold text-slate-900 dark:text-white text-sm">{item.estimated_cost}</p>
                  </div>
                )}
                {item.recommended_time && (
                  <div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1">
                      <Clock className="w-3 h-3" /> Time
                    </p>
                    <p className="font-semibold text-slate-900 dark:text-white text-sm">{item.recommended_time}</p>
                  </div>
                )}
                {typeof item.location_enrichment?.rating === "number" && (
                  <div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1">
                      <Star className="w-3 h-3" /> Rating
                    </p>
                    <p className="font-semibold text-slate-900 dark:text-white text-sm">
                      {item.location_enrichment.rating.toFixed(1)}
                      {item.location_enrichment.user_ratings_total != null &&
                        ` (${item.location_enrichment.user_ratings_total.toLocaleString()})`}
                    </p>
                  </div>
                )}
                {item.group_size && item.group_size > 0 && (
                  <div>
                    <p className="text-xs text-slate-600 dark:text-slate-400 mb-1 flex items-center gap-1">
                      <Users className="w-3 h-3" /> Group
                    </p>
                    <p className="font-semibold text-slate-900 dark:text-white text-sm">{item.group_size} people</p>
                  </div>
                )}
              </div>

              {/* Description */}
              {item.detailed_description && (
                <div>
                  <h3 className="font-semibold text-slate-900 dark:text-white mb-2">Description</h3>
                  <p className="text-slate-700 dark:text-slate-300 leading-relaxed">{item.detailed_description}</p>
                </div>
              )}

              {/* Actions & Food Type */}
              {item.actions && item.actions.length > 0 && (
                <div>
                  <h3 className="font-semibold text-slate-900 dark:text-white mb-2">Activities</h3>
                  <div className="flex flex-wrap gap-2">
                    {item.actions.map((action) => (
                      <span
                        key={action}
                        className="px-3 py-1 bg-emerald-100 dark:bg-emerald-900/30 text-emerald-700 dark:text-emerald-300 rounded-full text-sm"
                      >
                        {action}
                      </span>
                    ))}
                  </div>
                </div>
              )}

              {item.food_type && item.food_type !== "N/A" && (
                <div>
                  <h3 className="font-semibold text-slate-900 dark:text-white mb-2">Food & Dining</h3>
                  <p className="text-slate-700 dark:text-slate-300">{item.food_type}</p>
                </div>
              )}

              {/* Accessibility */}
              {item.accessibility && item.accessibility !== "N/A" && (
                <div>
                  <h3 className="font-semibold text-slate-900 dark:text-white mb-2">Accessibility</h3>
                  <p className="text-slate-700 dark:text-slate-300 text-sm">{item.accessibility}</p>
                </div>
              )}

              {/* Grounded Knowledge */}
              {item.grounded_knowledge && item.grounded_knowledge !== "N/A" && (
                <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg p-4 border border-blue-200 dark:border-blue-800">
                  <h3 className="font-semibold text-blue-900 dark:text-blue-300 mb-2">Did You Know?</h3>
                  <p className="text-blue-800 dark:text-blue-200 text-sm">{item.grounded_knowledge}</p>
                </div>
              )}

              {/* Local Insights */}
              {item.local_insights && (
                <div className="bg-emerald-50 dark:bg-emerald-900/20 rounded-lg p-4 border border-emerald-200 dark:border-emerald-800">
                  <h3 className="font-semibold text-emerald-900 dark:text-emerald-300 mb-2">Local Insights</h3>
                  <p className="text-emerald-800 dark:text-emerald-200 text-sm">{item.local_insights}</p>
                </div>
              )}

              {/* Links */}
              <div className="flex gap-3 pt-4">
                {item.location_enrichment?.google_place_id && (
                  <a
                    href={`https://www.google.com/maps/place/?q=place_id:${item.location_enrichment.google_place_id}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex-1 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-medium flex items-center justify-center gap-2 transition-colors"
                  >
                    <ExternalLink className="w-4 h-4" />
                    Google Maps
                  </a>
                )}
                {isKoreaCountry() && item.location_enrichment?.kakao_place_id && (
                  <a
                    href={`https://place.map.kakao.com/${item.location_enrichment.kakao_place_id}`}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex-1 px-4 py-2 bg-yellow-400 hover:bg-yellow-500 text-yellow-900 rounded-lg font-medium flex items-center justify-center gap-2 transition-colors"
                  >
                    <ExternalLink className="w-4 h-4" />
                    Kakao Maps
                  </a>
                )}
                {item.website && item.website !== "N/A" && (
                  <a
                    href={item.website}
                    target="_blank"
                    rel="noopener noreferrer"
                    className="flex-1 px-4 py-2 bg-slate-200 dark:bg-slate-800 hover:bg-slate-300 dark:hover:bg-slate-700 text-slate-900 dark:text-white rounded-lg font-medium flex items-center justify-center gap-2 transition-colors"
                  >
                    <ExternalLink className="w-4 h-4" />
                    Website
                  </a>
                )}
              </div>
            </div>
          </div>
        </div>
      </div>

      {/* Image Zoom Overlay */}
      {zoomedImageIndex !== null && (
        <div
          className="fixed inset-0 z-[60] bg-black/95 flex items-center justify-center"
          onClick={() => setZoomedImageIndex(null)}
        >
          <button
            onClick={() => setZoomedImageIndex(null)}
            className="absolute top-4 right-4 z-10 p-2 bg-white/10 hover:bg-white/20 rounded-full transition-colors"
            aria-label="Close zoom"
          >
            <X className="w-6 h-6 text-white" />
          </button>

          {zoomedImageIndex > 0 && (
            <button
              onClick={(e) => {
                e.stopPropagation()
                setZoomedImageIndex(prev => prev === null ? null : prev - 1)
              }}
              className="absolute left-4 z-10 p-3 bg-white/10 hover:bg-white/20 rounded-full transition-colors"
              aria-label="Previous image"
            >
              <ChevronLeft className="w-8 h-8 text-white" />
            </button>
          )}

          {zoomedImageIndex < images.length - 1 && (
            <button
              onClick={(e) => {
                e.stopPropagation()
                setZoomedImageIndex(prev => prev === null ? null : prev + 1)
              }}
              className="absolute right-4 z-10 p-3 bg-white/10 hover:bg-white/20 rounded-full transition-colors"
              aria-label="Next image"
            >
              <ChevronRight className="w-8 h-8 text-white" />
            </button>
          )}

          <div
            className="max-w-full max-h-full p-8"
            onClick={(e) => e.stopPropagation()}
          >
            <img
              src={images[zoomedImageIndex] || "https://picsum.photos/800/600"}
              alt={`${item.main_subject} - Image ${zoomedImageIndex + 1}`}
              className="max-w-full max-h-[90vh] w-auto h-auto object-contain rounded-lg"
            />
          </div>

          <div className="absolute bottom-4 left-1/2 -translate-x-1/2 bg-white/10 backdrop-blur-md px-4 py-2 rounded-full text-white text-sm">
            {zoomedImageIndex + 1} / {images.length}
          </div>
        </div>
      )}
    </div>
  )
}
