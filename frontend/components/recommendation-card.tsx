"use client"

import { useState, useEffect, useRef } from "react"
import { MapPin, Clock, DollarSign, Sparkles, Bookmark, Check, ChevronLeft, ChevronRight, X, Image, Video, Star } from "lucide-react"
import type { Recommendation } from "@/lib/types"
import LazyImage, { ShimmerPlaceholder } from "./lazy-image"
import { isKoreaCountry, getImageGCSKey } from "@/lib/country-config"

interface RecommendationCardProps {
  item: Recommendation
  isSelected?: boolean
  onSelect?: () => void
  onLoadFullData?: () => void
  videoCount?: number
}

export default function RecommendationCard({ item, isSelected = false, onSelect, onLoadFullData, videoCount }: RecommendationCardProps) {
  const [isSaving, setIsSaving] = useState(false)
  const [isSaved, setIsSaved] = useState(false)
  const [isMounted, setIsMounted] = useState(false)
  const [hasCheckedStatus, setHasCheckedStatus] = useState(false)
  const [hasLoadedFullData, setHasLoadedFullData] = useState(false)
  const [zoomedImageIndex, setZoomedImageIndex] = useState<number | null>(null)
  const [allImages, setAllImages] = useState<string[]>([])
  const [imagesLoading, setImagesLoading] = useState(false)
  const [imagePage, setImagePage] = useState(0)
  const [imageErrors, setImageErrors] = useState<Set<number>>(new Set())
  const [imagesFetched, setImagesFetched] = useState(false)
  const cardRef = useRef<HTMLDivElement>(null)
  const imageKey = getImageGCSKey(item)

  // Check if we have minimal data only (no main_subject means minimal)
  const isMinimalData = !item.main_subject || item.main_subject === ''

  // Update hasLoadedFullData when item changes from minimal to full
  useEffect(() => {
    if (!isMinimalData && hasLoadedFullData) {
      // Full data has been loaded, card will re-render with full content
    }
  }, [isMinimalData, hasLoadedFullData])

  // Set mounted state after hydration to avoid hydration mismatch
  useEffect(() => {
    setIsMounted(true)
  }, [])

  // Lazy load full data and saved status when card enters viewport
  useEffect(() => {
    if (!isMounted || !item._id) {
      return
    }

    const cardElement = cardRef.current
    if (!cardElement) {
      return
    }

    // Create Intersection Observer to detect when card enters viewport
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            // Load full data if we only have minimal data
            if (isMinimalData && !hasLoadedFullData && onLoadFullData) {
              setHasLoadedFullData(true)
              onLoadFullData()
            }

            // Check saved status when card is first visible
            if (!hasCheckedStatus) {
              setHasCheckedStatus(true)

              const checkSavedStatus = async () => {
                try {
                  const response = await fetch(
                    `/api/saved-recommendations?place_id=${encodeURIComponent(item._id ?? '')}&user_id=anonymous`
                  )

                  if (response.ok) {
                    const data = await response.json()
                    setIsSaved(data.isSaved)
                  }
                } catch (error) {
                  console.error('Error checking saved status:', error)
                }
              }

              checkSavedStatus()
            }

            // Disconnect observer after first check
            if (!isMinimalData || hasLoadedFullData) {
              observer.disconnect()
            }
          }
        })
      },
      {
        rootMargin: '50px', // Start loading 50px before card enters viewport
        threshold: 0.1 // Trigger when 10% of card is visible
      }
    )

    observer.observe(cardElement)

    // Cleanup observer on unmount
    return () => {
      observer.disconnect()
    }
  }, [isMounted, item._id, hasCheckedStatus, isMinimalData, hasLoadedFullData, onLoadFullData])

  // Fetch all available images for pagination
  useEffect(() => {
    if (!isMounted || !imageKey) return

    const cardElement = cardRef.current
    if (!cardElement) return

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting && !imagesFetched && !imagesLoading) {
            const fetchImages = async () => {
              try {
                setImagesLoading(true)
                const response = await fetch(`/api/images/${imageKey}`)
                if (response.ok) {
                  const imageNames = await response.json()
                  if (imageNames.length > 0) {
                    setAllImages(imageNames.map((name: string) => `/api/images/show/${imageKey}/${name}`))
                  }
                }
              } catch (error) {
                console.error('Failed to fetch images:', error)
              } finally {
                setImagesLoading(false)
                setImagesFetched(true)
              }
            }
            fetchImages()
          }
        })
      },
      { rootMargin: '50px', threshold: 0.1 }
    )

    observer.observe(cardElement)
    return () => observer.disconnect()
  }, [isMounted, imageKey, imagesFetched, imagesLoading])

  // Calculate gallery sources based on pagination
  const imagesPerPage = 3
  const gallerySources = allImages.length > 0
    ? allImages.slice(imagePage * imagesPerPage, (imagePage + 1) * imagesPerPage)
    : (imageKey ? Array.from({ length: 3 }, (_, idx) => `/api/images/show/${imageKey}/image_${idx + 1}.jpg`) : [])

  const totalPages = Math.ceil(allImages.length / imagesPerPage)
  const hasNextPage = imagePage < totalPages - 1
  const hasPrevPage = imagePage > 0

  // Keyboard navigation for zoomed images
  useEffect(() => {
    if (zoomedImageIndex === null) return

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        setZoomedImageIndex(null)
      } else if (e.key === 'ArrowLeft') {
        setZoomedImageIndex(prev => prev === null ? null : Math.max(0, prev - 1))
      } else if (e.key === 'ArrowRight') {
        const maxIndex = allImages.length > 0 ? allImages.length - 1 : gallerySources.length - 1
        setZoomedImageIndex(prev => prev === null ? null : Math.min(maxIndex, prev + 1))
      }
    }

    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [zoomedImageIndex, allImages.length, gallerySources.length])

  const handleSave = async (e: React.MouseEvent) => {
    e.stopPropagation()

    if (isSaving || !isMounted) return

    setIsSaving(true)
    try {
      if (isSaved) {
        // Unsave the recommendation
        const response = await fetch(
          `/api/saved-recommendations?place_id=${encodeURIComponent(item._id || '')}&user_id=anonymous`,
          {
            method: 'DELETE',
          }
        )

        if (response.ok) {
          setIsSaved(false)
        } else {
          console.error('Failed to unsave recommendation')
        }
      } else {
        // Save the recommendation
        const response = await fetch('/api/saved-recommendations', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            recommendation: item
          }),
        })

        if (response.ok) {
          setIsSaved(true)
        } else {
          console.error('Failed to save recommendation')
        }
      }
    } catch (error) {
      console.error('Error saving/unsaving recommendation:', error)
    } finally {
      setIsSaving(false)
    }
  }

  const renderImage = (src?: string, seedOffset = 0, imageIndex?: number) => {
    const handleImageClick = (e: React.MouseEvent) => {
      if (imageIndex !== undefined && src && !imageErrors.has(imageIndex)) {
        e.stopPropagation()
        setZoomedImageIndex(imageIndex)
      }
    }

    // Show icon fallback when no image is available or image failed to load
    if (!src || (imageIndex !== undefined && imageErrors.has(imageIndex))) {
      return (
        <div className="w-full h-full flex items-center justify-center bg-slate-200 dark:bg-slate-800">
          <Image className="w-16 h-16 text-slate-400 dark:text-slate-600" />
        </div>
      )
    }

    return (
      <div onClick={handleImageClick} className={`relative w-full h-full overflow-hidden ${imageErrors.has(imageIndex ?? -1) ? '' : 'cursor-zoom-in'}`}>
        <LazyImage
          src={src}
          alt={item.main_subject}
          className="absolute inset-0 w-full h-full object-cover object-center"
          placeholder={<ShimmerPlaceholder />}
          effect="opacity"
          onError={() => {
            if (imageIndex !== undefined) {
              setImageErrors(prev => new Set(prev).add(imageIndex))
            }
          }}
          wrapperClassName="absolute inset-0 w-full h-full"
          wrapperProps={{ style: { display: 'block', width: '100%', height: '100%' } }}
        />
      </div>
    )
  }

  return (
    <div
      ref={cardRef}
      data-card-id={item._id}
      onClick={onSelect}
      className={`group relative overflow-hidden rounded-2xl cursor-pointer transition-all duration-300 w-full ${isSelected
        ? "bg-emerald-50/50 dark:bg-emerald-900/20 shadow-xl"
        : "bg-gradient-to-br from-slate-50 to-slate-100 dark:from-slate-950 dark:to-slate-900 hover:shadow-xl"
        }`}
    >
      <div className="p-4 sm:p-5 md:p-6 space-y-5">
        <div className="grid gap-2 sm:gap-3 sm:grid-cols-[2fr_1fr] h-64 sm:h-72 md:h-80 rounded-2xl overflow-hidden w-full">
          <div className="relative rounded-2xl overflow-hidden min-w-0">
            {renderImage(gallerySources[0], 1, 0)}
            <div className="absolute inset-x-0 bottom-0 bg-gradient-to-t from-black/45 via-black/10 to-transparent p-4 text-white flex items-center justify-between text-xs backdrop-blur-[2px] pointer-events-none">
              <span className="font-semibold truncate max-w-[70%]">{item.location.location}</span>
              {item.actions && item.actions.length > 0 && (
                <span className="px-2 py-0.5 bg-white/25 rounded-full backdrop-blur-sm">{item.actions.length} tips</span>
              )}
            </div>
          </div>
          <div className="hidden sm:grid grid-rows-2 gap-2 min-w-0">
            <div className="rounded-2xl overflow-hidden">{renderImage(gallerySources[1], 2, 1)}</div>
            <div className="rounded-2xl overflow-hidden">{renderImage(gallerySources[2], 3, 2)}</div>
          </div>
        </div>

        {/* Image Pagination Controls */}
        {allImages.length > imagesPerPage && (
          <div className="flex items-center justify-center gap-2">
            <button
              onClick={(e) => {
                e.stopPropagation()
                if (hasPrevPage) setImagePage(prev => prev - 1)
              }}
              disabled={!hasPrevPage}
              className="p-1 rounded-full bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              aria-label="Previous images"
            >
              <ChevronLeft className="w-4 h-4" />
            </button>
            <span className="text-xs text-slate-600 dark:text-slate-400">
              {imagePage + 1} / {totalPages}
            </span>
            <button
              onClick={(e) => {
                e.stopPropagation()
                if (hasNextPage) setImagePage(prev => prev + 1)
              }}
              disabled={!hasNextPage}
              className="p-1 rounded-full bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 disabled:opacity-50 disabled:cursor-not-allowed transition-colors"
              aria-label="Next images"
            >
              <ChevronRight className="w-4 h-4" />
            </button>
          </div>
        )}

        <div className="flex flex-wrap items-start gap-3">
          <div className="flex-1 min-w-0">
            {isMinimalData ? (
              <>
                <div className="h-6 bg-slate-200 dark:bg-slate-700 rounded animate-pulse mb-2 w-3/4"></div>
                <div className="h-4 bg-slate-200 dark:bg-slate-700 rounded animate-pulse w-1/2"></div>
              </>
            ) : (
              <>
                <h3 className="text-base md:text-lg font-semibold text-slate-900 dark:text-white leading-tight line-clamp-2">
                  {item.main_subject}
                </h3>
                <p className="mt-1 text-sm text-slate-600 dark:text-slate-400 flex items-center gap-1">
                  <MapPin className="w-4 h-4 text-emerald-500 flex-shrink-0" />
                  <span className="truncate">{item.location.location}</span>
                </p>
              </>
            )}
          </div>
          <div className="flex items-center gap-2 flex-shrink-0">
            {item.mood && (
              <span className="px-3 py-1 text-xs font-semibold bg-emerald-100 dark:bg-emerald-900/40 text-emerald-700 dark:text-emerald-300 rounded-full uppercase tracking-wide">
                {item.mood}
              </span>
            )}
            {item.actions && item.actions.length > 0 && (
              <button
                onClick={(e) => {
                  e.stopPropagation()
                }}
                className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium bg-white dark:bg-slate-700/80 border border-slate-200 dark:border-slate-600 rounded-full text-slate-600 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-600 transition-colors"
                title={item.actions.join(", ")}
              >
                <Sparkles className="w-4 h-4" />
                Guide
              </button>
            )}
          </div>
        </div>

        {isMinimalData ? (
          <div className="space-y-2">
            <div className="h-4 bg-slate-200 dark:bg-slate-700 rounded animate-pulse w-full"></div>
            <div className="h-4 bg-slate-200 dark:bg-slate-700 rounded animate-pulse w-5/6"></div>
            <div className="h-4 bg-slate-200 dark:bg-slate-700 rounded animate-pulse w-4/6"></div>
          </div>
        ) : (
          <p className="text-sm md:text-base text-slate-600 dark:text-slate-300 leading-relaxed line-clamp-3 md:line-clamp-4">
            {item.detailed_description}
          </p>
        )}

        <div className="flex flex-wrap items-center gap-2">
          {item.category && (
            <span className="px-3 py-1 text-xs font-semibold bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-300 rounded-full">
              {item.category}
            </span>
          )}
          {videoCount !== undefined && videoCount > 1 && (
            <span
              className="px-3 py-1 text-xs font-semibold bg-emerald-100 dark:bg-emerald-900/40 text-emerald-700 dark:text-emerald-300 rounded-full flex items-center gap-1.5"
              title={`Featured in ${videoCount} videos`}
            >
              <Video className="w-3 h-3" />
              {videoCount} videos
            </span>
          )}
          {item.estimated_cost && (
            <span className="px-3 py-1 text-xs font-semibold bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-300 rounded-full flex items-center gap-1.5">
              <DollarSign className="w-3 h-3" />
              {item.estimated_cost}
            </span>
          )}
          {typeof item.location_enrichment?.rating === "number" && (
            <span className="px-3 py-1 text-xs font-semibold bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-300 rounded-full flex items-center gap-1.5">
              <Star className="w-3 h-3 fill-current" />
              {item.location_enrichment.rating.toFixed(1)}
              {item.location_enrichment.user_ratings_total != null && (
                <span className="opacity-70">({item.location_enrichment.user_ratings_total.toLocaleString()})</span>
              )}
            </span>
          )}
          {item.recommended_time && (
            <span className="px-3 py-1 text-xs font-semibold bg-slate-100 dark:bg-slate-700 text-slate-700 dark:text-slate-300 rounded-full flex items-center gap-1.5">
              <Clock className="w-3 h-3" />
              {item.recommended_time}
            </span>
          )}
        </div>

        <div className="flex flex-wrap gap-2">
          <button
            onClick={handleSave}
            disabled={isSaving || !isMounted}
            className={`px-3.5 py-2 text-xs font-semibold rounded-full transition-colors duration-200 flex items-center gap-1.5 ${isSaved
              ? 'bg-emerald-500 hover:bg-emerald-600 text-white'
              : 'bg-slate-200 dark:bg-slate-700 hover:bg-slate-300 dark:hover:bg-slate-600 text-slate-700 dark:text-slate-200'
              } ${(isSaving || !isMounted) ? 'opacity-50 cursor-not-allowed' : 'cursor-pointer'}`}
            title={isSaved ? 'Click to unsave' : 'Save recommendation'}
          >
            {!isMounted ? (
              <>
                <Bookmark className="w-3.5 h-3.5" />
                Save
              </>
            ) : isSaved ? (
              <>
                <Check className="w-3.5 h-3.5" />
                Saved
              </>
            ) : (
              <>
                <Bookmark className="w-3.5 h-3.5" />
                {isSaving ? 'Saving...' : 'Save'}
              </>
            )}
          </button>
          {isKoreaCountry() && item.location_enrichment?.kakao_place_id && (
            <a
              href={`https://place.map.kakao.com/${item.location_enrichment.kakao_place_id}`}
              target="_blank"
              rel="noopener noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="px-3.5 py-2 text-xs font-semibold bg-yellow-400 hover:bg-yellow-500 text-yellow-900 rounded-full transition-colors duration-200"
            >
              Kakao
            </a>
          )}
          {item.location_enrichment?.google_place_id && (
            <a
              href={`https://www.google.com/maps/place/?q=place_id:${item.location_enrichment.google_place_id}`}
              target="_blank"
              rel="noopener noreferrer"
              onClick={(e) => e.stopPropagation()}
              className="px-3.5 py-2 text-xs font-semibold bg-blue-600 hover:bg-blue-700 text-white rounded-full transition-colors duration-200"
            >
              Google Maps
            </a>
          )}
        </div>
      </div>

      {/* Image Zoom Overlay */}
      {zoomedImageIndex !== null && (
        <div
          className="fixed inset-0 z-50 bg-black/95 flex items-center justify-center"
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

          {zoomedImageIndex < gallerySources.length - 1 && (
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
            {imageErrors.has(zoomedImageIndex) ? (
              <div className="flex items-center justify-center bg-slate-200 dark:bg-slate-800 rounded-lg p-16">
                <Image className="w-32 h-32 text-slate-400 dark:text-slate-600" />
              </div>
            ) : (
              <img
                src={allImages.length > 0 ? allImages[zoomedImageIndex] : gallerySources[zoomedImageIndex]}
                alt={`${item.main_subject} - Image ${zoomedImageIndex + 1}`}
                className="max-w-full max-h-[90vh] w-auto h-auto object-contain rounded-lg"
                onError={() => {
                  setImageErrors(prev => new Set(prev).add(zoomedImageIndex))
                }}
              />
            )}
          </div>

          <div className="absolute bottom-4 left-1/2 -translate-x-1/2 bg-white/10 backdrop-blur-md px-4 py-2 rounded-full text-white text-sm">
            {zoomedImageIndex + 1} / {allImages.length > 0 ? allImages.length : gallerySources.length}
          </div>
        </div>
      )}
    </div>
  )
}
