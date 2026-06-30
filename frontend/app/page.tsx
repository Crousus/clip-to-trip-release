"use client"

import { useState, useMemo, useEffect, useRef } from "react"
import { useRouter } from "next/navigation"
import { MapPin, Loader2, Video } from "lucide-react"
import dynamic from "next/dynamic"
import TravelMap from "@/components/travel-map"
import PreviewModal from "@/components/preview-modal"
import AIRecommendationPanel from "@/components/ai-recommendation-panel"
import RecommendationCard from "@/components/recommendation-card"
import CountrySelector from "@/components/country-selector"
import type { Recommendation, PlaceDocument, MinimalRecommendation, DedupedRecommendation } from "@/lib/types"
import { loadMinimalRecommendations, loadFullRecommendation, loadRecommendations, searchRecommendations, placeToRecommendation, StaleIdError } from "@/lib/data"
import { getCurrentCountry, getAvailableCountries, getImageGCSKey, type CountryOption } from "@/lib/country-config"
import { getMapCenterForCountry } from "@/lib/map-config"
import { setInspireSelection } from "@/store/selection-store"

const SearchBar = dynamic(() => import("@/components/search-bar"), { ssr: false })

export default function Home() {
  const router = useRouter()
  const [minimalRecommendations, setMinimalRecommendations] = useState<MinimalRecommendation[]>([])
  const [fullRecommendations, setFullRecommendations] = useState<Map<string, Recommendation>>(new Map())
  const [visibleCount, setVisibleCount] = useState(15)
  const [loadingFullData, setLoadingFullData] = useState<Set<string>>(new Set())
  const [searchQuery, setSearchQuery] = useState("")
  const [searchResults, setSearchResults] = useState<Recommendation[]>([])
  const [isSearching, setIsSearching] = useState(false)
  const [isRagSearching, setIsRagSearching] = useState(false)
  const [ragSearchResults, setRagSearchResults] = useState<Recommendation[]>([])
  const [searchMode, setSearchMode] = useState<'mongo' | 'rag'>('mongo')
  const [selectedLocation, setSelectedLocation] = useState<Recommendation | null>(null)
  const [previewItem, setPreviewItem] = useState<Recommendation | null>(null)
  const [loading, setLoading] = useState(true)
  const [filters, setFilters] = useState({
    selectedCategories: new Set<string>(), // Empty = all categories selected
    cost: "all",
    showSavedOnly: false,
  })
  const [savedPlaceIds, setSavedPlaceIds] = useState<Set<string>>(new Set())
  const [showAIPanel, setShowAIPanel] = useState(false)
  const [viewportBounds, setViewportBounds] = useState<{ north: number; south: number; east: number; west: number } | null>(null)
  const cardContainerRef = useRef<HTMLDivElement>(null)
  const loadMoreRef = useRef<HTMLDivElement>(null)
  const [availableCountries, setAvailableCountries] = useState<CountryOption[]>([{ code: 'korea', displayName: 'South Korea' }])
  const [mapCenter, setMapCenter] = useState<[number, number]>([36.0, 128.0])
  const [mapZoom, setMapZoom] = useState<number>(7)

  useEffect(() => {
    const loadCountries = async () => {
      const countries = await getAvailableCountries()
      setAvailableCountries(countries)
      const country = getCurrentCountry()
      const countryData = countries.find(c => c.code === country)
      if (countryData?.mapCenter) {
        setMapCenter([countryData.mapCenter.lat, countryData.mapCenter.lng])
        setMapZoom(countryData.mapCenter.zoom)
      } else {
        const mapConfig = getMapCenterForCountry(country)
        setMapCenter([mapConfig.lat, mapConfig.lng])
        setMapZoom(mapConfig.zoom)
      }
    }
    loadCountries()
  }, [])

  // Single-flight guard so multiple stale cards don't trigger N parallel refetches.
  const minimalRefetchInFlight = useRef(false)

  const refetchMinimalData = async () => {
    if (minimalRefetchInFlight.current) return
    minimalRefetchInFlight.current = true
    try {
      const minimalData = await loadMinimalRecommendations()
      setMinimalRecommendations(minimalData)
      // Old _ids may have pointed at full records that no longer match; drop the cache.
      setFullRecommendations(new Map())
    } catch (error) {
      console.error('Error refetching minimal recommendations:', error)
    } finally {
      minimalRefetchInFlight.current = false
    }
  }

  // Load minimal recommendations on mount
  useEffect(() => {
    const loadData = async () => {
      try {
        const minimalData = await loadMinimalRecommendations()
        setMinimalRecommendations(minimalData)
      } catch (error) {
        console.error('Error loading minimal recommendations:', error)
      } finally {
        setLoading(false)
      }
    }
    loadData()
  }, [])

  // Handle search
  useEffect(() => {
    const performSearch = async () => {
      if (!searchQuery.trim()) {
        setSearchResults([])
        setIsSearching(false)
        return
      }

      setIsSearching(true)
      try {
        const results = await searchRecommendations(searchQuery)
        setSearchResults(results)
      } catch (error) {
        console.error('Error searching recommendations:', error)
        setSearchResults([])
      } finally {
        setIsSearching(false)
      }
    }

    const timeoutId = setTimeout(performSearch, 300) // Debounce search
    return () => clearTimeout(timeoutId)
  }, [searchQuery])

  const handleRagSearch = async () => {
    if (!searchQuery.trim()) return

    setIsRagSearching(true)
    setSearchMode('rag')
    try {
      const country = getCurrentCountry()
      const response = await fetch(`/api/rag-search?q=${encodeURIComponent(searchQuery)}&country=${encodeURIComponent(country)}`)
      if (!response.ok) {
        throw new Error('RAG search failed')
      }
      const places: PlaceDocument[] = await response.json()
      const recommendations = places.map(placeToRecommendation)
      setRagSearchResults(recommendations)

    } catch (error) {
      console.error('Error during RAG search:', error)
      setRagSearchResults([])
    } finally {
      setIsRagSearching(false)
    }
  }

  // Warm the browser's HTTP cache for the first three preview images of a card,
  // so they're already downloaded by the time the card is scrolled into view.
  const prefetchedImageKeys = useRef<Set<string>>(new Set())
  const prefetchPreviewImages = (item: { location_enrichment?: { google_place_id?: string; kakao_place_id?: string } }) => {
    const imageKey = getImageGCSKey(item)
    if (!imageKey || prefetchedImageKeys.current.has(imageKey)) {
      return
    }
    prefetchedImageKeys.current.add(imageKey)
    for (let i = 1; i <= 3; i++) {
      const img = new window.Image()
      img.src = `/api/images/show/${imageKey}/image_${i}.jpg`
    }
  }

  // Load full recommendation data when needed
  const loadFullDataForId = async (id: string) => {
    if (fullRecommendations.has(id) || loadingFullData.has(id)) {
      return
    }

    setLoadingFullData(prev => new Set(prev).add(id))
    try {
      const full = await loadFullRecommendation(id)
      if (full) {
        setFullRecommendations(prev => new Map(prev).set(id, full))
      }
    } catch (error) {
      if (error instanceof StaleIdError) {
        // Pipeline swap left this _id orphaned; refetch minimal data so the
        // client picks up the new _ids and self-heals.
        console.warn(`Stale _id detected (${id}); refetching minimal data`)
        refetchMinimalData()
      } else {
        console.error('Error loading full recommendation:', error)
      }
    } finally {
      setLoadingFullData(prev => {
        const next = new Set(prev)
        next.delete(id)
        return next
      })
    }
  }

  // Scroll to selected card when selection changes
  useEffect(() => {
    if (selectedLocation && cardContainerRef.current) {
      const cardElement = cardContainerRef.current.querySelector(`[data-card-id="${selectedLocation._id}"]`)
      if (cardElement) {
        // Scroll using main page scrollbar - instant jump to prevent image loading during scroll
        const elementRect = cardElement.getBoundingClientRect()
        const offsetTop = elementRect.top + window.scrollY - 100 // 100px offset from top

        window.scrollTo({ top: offsetTop, behavior: 'auto' })
      }
    }
  }, [selectedLocation])

  // Filtered per-video docs (pre-dedup). Used by the Inspire flow, which
  // needs every underlying record so it can group by source_video_id.
  const filteredMinimalRecommendations = useMemo(() => {
    let results = [...minimalRecommendations]

    if (viewportBounds) {
      results = results.filter((rec) => {
        if (!rec.coordinates) return false
        const [lat, lng] = rec.coordinates
        return lat >= viewportBounds.south && lat <= viewportBounds.north && lng >= viewportBounds.west && lng <= viewportBounds.east
      })
    }

    if (filters.selectedCategories.size > 0) {
      results = results.filter((r) => filters.selectedCategories.has(r.category))
    }

    if (filters.showSavedOnly) {
      results = results.filter((r) => r._id && savedPlaceIds.has(r._id))
    }

    return results
  }, [minimalRecommendations, viewportBounds, filters.selectedCategories, filters.showSavedOnly, savedPlaceIds])

  // Collapse per-video docs into one entry per physical place, keyed by
  // google_place_id || kakao_place_id. Records with neither pass through as
  // groups of one (keyed by _id). First doc in each group wins as canonical.
  const mapMinimalRecommendations = useMemo<DedupedRecommendation[]>(() => {
    const groups = new Map<string, MinimalRecommendation[]>()
    filteredMinimalRecommendations.forEach((rec) => {
      const placeKey = (rec.google_place_id || '').trim() || (rec.kakao_place_id || '').trim()
      const key = placeKey || `__noid__${rec._id}`
      const existing = groups.get(key)
      if (existing) {
        existing.push(rec)
      } else {
        groups.set(key, [rec])
      }
    })
    return Array.from(groups.values()).map((group) => {
      const canonical = group[0]
      return {
        ...canonical,
        videoCount: group.length,
        videoDocIds: group.map((r) => r._id),
      }
    })
  }, [filteredMinimalRecommendations])

  // _id → videoCount lookup so cards can render the "N videos" badge without
  // adding the field to the Recommendation type.
  const videoCountById = useMemo(() => {
    const m = new Map<string, number>()
    mapMinimalRecommendations.forEach((d) => m.set(d._id, d.videoCount))
    return m
  }, [mapMinimalRecommendations])

  // Memoize map recommendations to prevent unnecessary re-renders when cards update
  const memoizedMapRecommendations = useMemo(() => {
    return mapMinimalRecommendations.map(m => ({
      _id: m._id,
      category: m.category,
      coordinates: m.coordinates,
      location: m.location,
      main_subject: '',
      detailed_description: '',
      source_video_id: '',
      is_korea: false,
      is_relevant: true,
      food_type: '',
      actions: [],
      setting: '',
      key_objects: [],
      mood: '',
      group_size: 0,
      transcript: '',
      transcript_en: '',
      ocr_text: '',
      relevant_caption: true,
      estimated_cost: '',
      recommended_time: '',
      accessibility: '',
      local_insights: '',
      grounded_knowledge: '',
      google_maps_link: '',
      website: '',
    }))
  }, [mapMinimalRecommendations])

  // Get visible minimal recommendations for cards (limited by visibleCount)
  const visibleMinimalRecommendations = useMemo(() => {
    return mapMinimalRecommendations.slice(0, visibleCount)
  }, [mapMinimalRecommendations, visibleCount])

  // Infinite scroll: load more when scrolling to bottom
  // Note: This effect must be defined AFTER mapMinimalRecommendations
  useEffect(() => {
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries[0].isIntersecting && visibleCount < mapMinimalRecommendations.length) {
          setVisibleCount(prev => Math.min(prev + 15, mapMinimalRecommendations.length))
        }
      },
      { threshold: 0.1 }
    )

    if (loadMoreRef.current) {
      observer.observe(loadMoreRef.current)
    }

    return () => {
      if (loadMoreRef.current) {
        observer.unobserve(loadMoreRef.current)
      }
    }
  }, [visibleCount, mapMinimalRecommendations.length])

  // Convert minimal to full recommendations for display (with lazy loading)
  const filteredRecommendations = useMemo(() => {
    // Use search results if searching (these are already full)
    if (searchMode === 'rag') {
      return ragSearchResults
    }
    if (searchQuery.trim()) {
      return searchResults
    }

    // For normal view, use visible minimal recommendations and convert to full where available
    return visibleMinimalRecommendations.map(minimal => {
      const full = fullRecommendations.get(minimal._id)
      if (full) {
        // Apply cost filter to full recommendations
        if (filters.cost !== "all" && full.estimated_cost !== filters.cost) {
          return null
        }
        return full
      }
      // Return minimal as partial recommendation (will be loaded when visible).
      // location_enrichment carries the IDs needed to build image URLs without
      // first fetching the full record — keeps preview-image prefetching cheap.
      return {
        _id: minimal._id,
        category: minimal.category,
        coordinates: minimal.coordinates,
        location: minimal.location,
        main_subject: '',
        detailed_description: '',
        source_video_id: minimal.source_video_id,
        is_korea: false,
        is_relevant: true,
        food_type: '',
        actions: [],
        setting: '',
        key_objects: [],
        mood: '',
        group_size: 0,
        transcript: '',
        transcript_en: '',
        ocr_text: '',
        relevant_caption: true,
        estimated_cost: '',
        recommended_time: '',
        accessibility: '',
        local_insights: '',
        grounded_knowledge: '',
        google_maps_link: '',
        website: '',
        location_enrichment: {
          original: '',
          geometry: { lat: minimal.coordinates[0], lng: minimal.coordinates[1] },
          google_place_id: minimal.google_place_id,
          kakao_place_id: minimal.kakao_place_id,
        },
      } as Recommendation
    }).filter((r): r is Recommendation => r !== null)
  }, [visibleMinimalRecommendations, fullRecommendations, searchQuery, searchResults, ragSearchResults, searchMode, filters.cost])

  // Update selected location when full data is loaded
  useEffect(() => {
    if (selectedLocation?._id) {
      const full = fullRecommendations.get(selectedLocation._id)
      if (full) {
        setSelectedLocation(full)
        setPreviewItem(prev => {
          // Only update if the preview modal is currently open and showing this item
          if (prev && prev._id === full._id) {
            return full
          }
          return prev
        })
      }
    }
  }, [selectedLocation?._id, fullRecommendations])

  const categories = useMemo(() => {
    return Array.from(new Set(minimalRecommendations.map((r) => r.category).filter(Boolean)))
  }, [minimalRecommendations])

  // Fetch saved place IDs when "Show Saved Only" is enabled
  useEffect(() => {
    if (filters.showSavedOnly) {
      const fetchSavedPlaces = async () => {
        try {
          const response = await fetch('/api/saved-recommendations/list?user_id=anonymous')
          if (response.ok) {
            const data = await response.json()
            const ids = new Set<string>(data.savedPlaces.map((p: any) => p.place_id))
            setSavedPlaceIds(ids)
          }
        } catch (error) {
          console.error('Failed to fetch saved places:', error)
        }
      }
      fetchSavedPlaces()
    }
  }, [filters.showSavedOnly])

  const costs = useMemo(() => {
    const c = new Set(Array.from(fullRecommendations.values()).map((r) => r.estimated_cost).filter(Boolean))
    return Array.from(c).sort()
  }, [fullRecommendations])

  // Handler for viewport changes
  const handleViewportChange = (bounds: { north: number; south: number; east: number; west: number }) => {
    setViewportBounds(bounds)
  }

  return (
    <main className="min-h-screen bg-gradient-to-br from-slate-50 to-slate-100 dark:from-slate-950 dark:to-slate-900">
      {/* Header */}
      <header className="sticky top-0 z-30 bg-white dark:bg-slate-950 border-b border-slate-200 dark:border-slate-800">
        <div className="max-w-[1800px] mx-auto px-2 sm:px-3 lg:px-4 pt-4 pb-3">
          <div className="grid grid-cols-1 xl:grid-cols-[0.55fr_0.45fr] gap-5 items-center">
            <div className="flex flex-col xl:flex-row xl:items-center gap-3">
              <div className="flex items-center gap-3">
                <div className="flex items-center gap-2">
                  <MapPin className="w-7 h-7 text-emerald-600 dark:text-emerald-400" />
                  <h1 className="text-2xl sm:text-[26px] font-semibold text-slate-900 dark:text-white leading-tight">Clip to Trip</h1>
                </div>
                <div className="flex items-center gap-2">
                  <div className="text-sm text-slate-600 dark:text-slate-400 whitespace-nowrap">
                    {mapMinimalRecommendations.length} places
                    {viewportBounds && (
                      <span className="ml-2 px-2 py-0.5 bg-emerald-100 dark:bg-emerald-900 text-emerald-700 dark:text-emerald-300 text-[11px] rounded-full">
                        Viewport filtered
                      </span>
                    )}
                  </div>
                  <CountrySelector availableCountries={availableCountries} />
                </div>
              </div>
            </div>
            <div className="flex-1 w-full">
              <SearchBar value={searchQuery} onChange={(v) => {
                setSearchQuery(v)
                setSearchMode('mongo')
              }} onAIClick={handleRagSearch} />
            </div>
          </div>
        </div>
      </header>

      {/* Floating Map */}
      <div className="fixed left-1/2 -translate-x-1/2 lg:left-[max(calc((100vw-1800px)/2+16px),16px)] lg:translate-x-0 top-[80px] sm:top-[90px] z-20 w-[calc(100vw-32px)] sm:w-[calc(100vw-48px)] lg:w-[50vw] min-[1150px]:w-[51vw] xl:w-[52vw] min-[1400px]:w-[53vw] 2xl:w-[calc((1800px*0.55)+24px)] max-w-[990px] px-2 sm:px-3 lg:px-4 pt-4">
        <div className="relative">
          <div className="relative bg-white dark:bg-slate-900 rounded-2xl xl:rounded-3xl shadow-2xl overflow-hidden border border-slate-200 dark:border-slate-800 min-h-[560px] sm:min-h-[600px] xl:min-h-[720px] h-[calc(100vh-180px)] sm:h-[calc(100vh-200px)] xl:h-[calc(100vh-220px)] max-h-[90vh] w-full transition-all duration-200">
            {/* Floating Filters with Glass Effect */}
            <div className="absolute top-4 right-4 z-10 flex flex-wrap gap-2">
              <select
                suppressHydrationWarning
                value={filters.cost}
                onChange={(e) => setFilters({ ...filters, cost: e.target.value })}
                className="px-3 py-2 rounded-xl border border-white/20 dark:border-white/10 bg-white/80 dark:bg-slate-900/80 backdrop-blur-md text-sm text-slate-900 dark:text-white transition-all duration-200 shadow-lg hover:bg-white/90 dark:hover:bg-slate-900/90"
              >
                <option value="all">All Prices</option>
                {costs.map((cost) => (
                  <option key={cost} value={cost}>
                    {cost}
                  </option>
                ))}
              </select>

              {(searchQuery || filters.selectedCategories.size > 0 || filters.cost !== "all" || filters.showSavedOnly) && (
                <button
                  onClick={() => {
                    setSearchQuery("")
                    setSearchResults([])
                    setFilters({ selectedCategories: new Set(), cost: "all", showSavedOnly: false })
                  }}
                  className="px-3 py-2 rounded-xl border border-white/20 dark:border-white/10 bg-white/80 dark:bg-slate-900/80 backdrop-blur-md text-slate-900 dark:text-white text-sm hover:bg-white/90 dark:hover:bg-slate-900/90 transition-all duration-200 shadow-lg"
                >
                  Clear Filters
                </button>
              )}
            </div>
            {loading ? (
              <div className="w-full h-full flex items-center justify-center">
                <div className="flex flex-col items-center gap-3">
                  <Loader2 className="w-8 h-8 text-emerald-600 animate-spin" />
                  <p className="text-slate-600 dark:text-slate-400">Loading map...</p>
                </div>
              </div>
            ) : (
              <TravelMap
                recommendations={memoizedMapRecommendations}
                selectedLocation={selectedLocation}
                onSelectLocation={(loc) => {
                  setSelectedLocation(loc)
                  setPreviewItem(loc)
                  // Load full data if not already loaded
                  if (loc._id && !fullRecommendations.has(loc._id)) {
                    loadFullDataForId(loc._id)
                  }
                }}
                onViewportChange={handleViewportChange}
                center={mapCenter}
                zoom={mapZoom}
                selectedCategories={filters.selectedCategories}
                onCategoryToggle={(category) => {
                  setFilters(prev => {
                    const newSelected = new Set(prev.selectedCategories)
                    if (newSelected.has(category)) {
                      newSelected.delete(category)
                    } else {
                      newSelected.add(category)
                    }
                    // If all categories are now selected, reset to empty Set (all selected by default)
                    if (newSelected.size === categories.length) {
                      return { ...prev, selectedCategories: new Set() }
                    }
                    return { ...prev, selectedCategories: newSelected }
                  })
                }}
                showSavedOnly={filters.showSavedOnly}
                onShowSavedToggle={() => {
                  setFilters(prev => ({ ...prev, showSavedOnly: !prev.showSavedOnly }))
                }}
              />
            )}
          </div>

          {/* Inspire by Selection Button - overlays map on small screens, sits below on larger screens */}
          <div className="absolute bottom-6 left-1/2 -translate-x-1/2 z-10 w-[calc(100%-2rem)] max-w-md px-4 sm:px-0 sm:static sm:translate-x-0 sm:left-auto sm:mt-4 sm:mx-auto">
            <button
              type="button"
              onClick={() => {
                if (!filteredMinimalRecommendations.length) return
                const country = getCurrentCountry()

                // Use the pre-dedup filtered list so Inspire receives every
                // underlying video doc (one Inspire section per video).
                const allFilteredRecommendations = filteredMinimalRecommendations.map(minimal => {
                  const full = fullRecommendations.get(minimal._id)
                  if (full) {
                    // Apply cost filter to full recommendations
                    if (filters.cost !== "all" && full.estimated_cost !== filters.cost) {
                      return null
                    }
                    return full
                  }
                  // Return minimal as partial recommendation
                  return {
                    _id: minimal._id,
                    category: minimal.category,
                    coordinates: minimal.coordinates,
                    location: minimal.location,
                    main_subject: '',
                    detailed_description: '',
                    source_video_id: minimal.source_video_id,
                    is_korea: false,
                    is_relevant: true,
                    food_type: '',
                    actions: [],
                    setting: '',
                    key_objects: [],
                    mood: '',
                    group_size: 0,
                    transcript: '',
                    transcript_en: '',
                    ocr_text: '',
                    relevant_caption: true,
                    estimated_cost: '',
                    recommended_time: '',
                    accessibility: '',
                    local_insights: '',
                    grounded_knowledge: '',
                    google_maps_link: '',
                    website: '',
                  } as Recommendation
                }).filter((r): r is Recommendation => r !== null)

                setInspireSelection({
                  country,
                  recommendations: allFilteredRecommendations,
                  createdAt: Date.now(),
                })
                router.push("/inspire")
              }}
              disabled={filteredMinimalRecommendations.length === 0 || loading}
              className="w-full inline-flex items-center justify-center gap-2 rounded-2xl bg-emerald-600 px-6 py-3 text-base font-semibold text-white shadow-2xl shadow-emerald-500/40 transition hover:bg-emerald-500 hover:shadow-emerald-500/50 disabled:cursor-not-allowed disabled:bg-slate-400 disabled:shadow-none"
            >
              <Video className="h-5 w-5" />
              Watch videos for selected places
            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      <div className="max-w-[1800px] mx-auto px-2 sm:px-3 lg:px-4 pt-4 pb-0">
        <div className="grid grid-cols-1 lg:grid-cols-[0.50fr_0.50fr] min-[1150px]:grid-cols-[0.51fr_0.49fr] xl:grid-cols-[0.52fr_0.48fr] min-[1400px]:grid-cols-[0.53fr_0.47fr] 2xl:grid-cols-[0.55fr_0.45fr] gap-6 xl:gap-10 items-stretch">
          {/* Spacer for Map */}
          <div className="order-1 min-w-0 lg:block hidden">
            <div className="min-h-[calc(100vh-180px)] sm:min-h-[calc(100vh-200px)] xl:min-h-[calc(100vh-220px)] w-full"></div>
          </div>

          {/* Sidebar - Recommendations List */}
          <div className="order-2 min-w-0 flex">
            <div className="bg-gradient-to-br from-slate-50 to-slate-100 dark:from-slate-950 dark:to-slate-900 rounded-t-2xl xl:rounded-t-3xl p-5 sm:p-6 pb-0 min-h-[560px] sm:min-h-[600px] xl:min-h-[720px] w-full flex flex-col">
              <div className="flex items-center justify-between gap-3 mb-5">
                <h2 className="text-lg font-semibold text-slate-900 dark:text-white">Highlights</h2>
                <span className="text-xs font-medium uppercase tracking-wide text-slate-400 dark:text-slate-500">
                  {mapMinimalRecommendations.length} options
                </span>
              </div>
              <div ref={cardContainerRef} className="space-y-4 pr-1">
                {loading ? (
                  <div className="flex items-center justify-center py-20">
                    <Loader2 className="w-6 h-6 text-emerald-600 animate-spin" />
                  </div>
                ) : filteredRecommendations.length === 0 ? (
                  <div className="flex items-center justify-center py-20 text-center">
                    <div className="max-w-sm px-4">
                      <div className="mb-4">
                        <MapPin className="w-12 h-12 text-slate-300 dark:text-slate-600 mx-auto mb-3" />
                      </div>
                      <p className="text-lg font-medium text-slate-700 dark:text-slate-300 mb-2">No places found</p>
                      <p className="text-sm text-slate-500 dark:text-slate-400 mb-4">
                        No recommendations match your current filters.
                      </p>
                      <p className="text-xs text-slate-400 dark:text-slate-500">
                        Try making a broader selection by adjusting your category, price range, or viewport filters to see more recommendations.
                      </p>
                    </div>
                  </div>
                ) : (
                  <>
                    {filteredRecommendations.map((rec, idx) => (
                      <RecommendationCard
                        key={rec._id || `${rec.location.location}-${rec.main_subject}-${Math.random()}`}
                        item={rec}
                        videoCount={rec._id ? videoCountById.get(rec._id) : undefined}
                        isSelected={selectedLocation?._id === rec._id}
                        onSelect={() => {
                          setSelectedLocation(rec)
                          setPreviewItem(rec)
                        }}
                        onLoadFullData={() => {
                          if (rec._id && !fullRecommendations.has(rec._id)) {
                            loadFullDataForId(rec._id)
                          }
                          // Warm preview images for the next 5 cards so they're cached
                          // before the user scrolls them into view.
                          for (let offset = 1; offset <= 5; offset++) {
                            const target = filteredRecommendations[idx + offset]
                            if (target) {
                              prefetchPreviewImages(target)
                            }
                          }
                        }}
                      />
                    ))}
                    {visibleCount < mapMinimalRecommendations.length && (
                      <div ref={loadMoreRef} className="flex items-center justify-center py-8">
                        <Loader2 className="w-6 h-6 text-emerald-600 animate-spin" />
                      </div>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>

          {/* AI Recommendation Panel */}
          {showAIPanel && (
            <div className="order-3 min-w-0">
              <AIRecommendationPanel recommendations={filteredRecommendations} onClose={() => setShowAIPanel(false)} />
            </div>
          )}
        </div>
      </div>

      {/* Preview Modal */}
      {previewItem && <PreviewModal item={previewItem} onClose={() => setPreviewItem(null)} />}
    </main>
  )
}
